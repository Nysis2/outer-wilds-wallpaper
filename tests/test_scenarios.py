"""Scénarios du premier lancement (jeu introuvable, Steam, Epic, Xbox / Game Pass, jeu incomplet,
PC sans Visual C++, dossier avec accents…), joués dans un bureau virtuel Wine :
  explorer /desktop=owessais,1280x800 C:\\py312\\python.exe test_scenarios.py EXE SORTIE_DIR [scénario…]
Le pilote répond lui-même aux boîtes de dialogue et vérifie le code de sortie et le journal.
Dossiers d'essai attendus dans C:\\essais (voir essais.sh). Chaque scénario a son propre %LOCALAPPDATA%.
"""
import ctypes, json, os, shutil, subprocess, sys, time, winreg
from ctypes import wintypes as W

u32, g32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
u32.GetDlgItem.restype = W.HWND; u32.GetDlgItem.argtypes = [W.HWND, ctypes.c_int]
u32.SendMessageW.restype = ctypes.c_ssize_t; u32.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.FindWindowExW.restype = W.HWND; u32.FindWindowExW.argtypes = [W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR]
u32.GetDlgItemTextW.argtypes = [W.HWND, ctypes.c_int, W.LPWSTR, ctypes.c_int]
u32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
u32.IsWindowVisible.argtypes = [W.HWND]; u32.IsWindow.argtypes = [W.HWND]
u32.GetDC.restype = W.HDC; u32.GetDC.argtypes = [W.HWND]
g32.CreateCompatibleDC.restype = W.HDC; g32.CreateCompatibleDC.argtypes = [W.HDC]
g32.CreateCompatibleBitmap.restype = W.HBITMAP; g32.CreateCompatibleBitmap.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int]
g32.SelectObject.restype = W.HANDLE; g32.SelectObject.argtypes = [W.HDC, W.HANDLE]
g32.BitBlt.argtypes = [W.HDC] + [ctypes.c_int] * 4 + [W.HDC, ctypes.c_int, ctypes.c_int, W.DWORD]
g32.GetDIBits.argtypes = [W.HDC, W.HBITMAP, W.UINT, W.UINT, ctypes.c_void_p, ctypes.c_void_p, W.UINT]
ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u32.EnumWindows.argtypes = [ENUM, W.LPARAM]

EXE, OUT = sys.argv[1], sys.argv[2]
CHOIX = sys.argv[3:]
E = r"C:\essais"
JEU = r"Z:\home\nico\.local\share\Steam\steamapps\common\Outer Wilds"
OK, ANNULER, OUI, NON = 1, 2, 6, 7
rapport = open(os.path.join(OUT, "rapport.txt"), "a", encoding="utf-8", buffering=1)
bilan = []


def note(*a):
    print(*a, file=rapport, flush=True)


def photo(nom):
    from PIL import Image
    w, h = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    dc = u32.GetDC(None); m = g32.CreateCompatibleDC(dc); b = g32.CreateCompatibleBitmap(dc, w, h); g32.SelectObject(m, b)
    g32.BitBlt(m, 0, 0, w, h, dc, 0, 0, 0x00CC0020)
    bi = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4); g32.GetDIBits(m, b, 0, h, buf, bi, 0)
    Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB").save(os.path.join(OUT, nom))


def dialogues(pid):
    """Boîtes de dialogue visibles du processus : [(hwnd, genre, texte)], genre = message / dossier / progression."""
    out = []

    def cb(h, _):
        p = W.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        c = ctypes.create_unicode_buffer(64); u32.GetClassNameW(h, c, 64)
        if p.value == pid and u32.IsWindowVisible(h) and c.value == "#32770":
            if u32.FindWindowExW(h, None, "msctls_progress32", None): out.append((h, "progression", ""))
            elif u32.FindWindowExW(h, None, "SysTreeView32", None): out.append((h, "dossier", ""))
            else:
                t = ctypes.create_unicode_buffer(4000); u32.GetDlgItemTextW(h, 0xFFFF, t, 4000)
                # vide = fenêtre encore en construction (la progression avant sa barre) : revue au tour suivant
                if t.value: out.append((h, "message", t.value))
        return True
    u32.EnumWindows(ENUM(cb), 0)
    return out


def reg_steam(chemin):
    if chemin is None:
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam")
        except OSError: pass
    else:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            winreg.SetValueEx(k, "SteamPath", 0, winreg.REG_SZ, chemin)


MANIFESTES = os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Epic", "EpicGamesLauncher", "Data", "Manifests")
PACKAGES = "AnnapurnaInteractive.OuterWilds_abcdefgh12345"


def menage():
    reg_steam(None)
    shutil.rmtree(os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Epic"), ignore_errors=True)
    if os.path.isdir(r"C:\XboxGames"): os.rename(r"C:\XboxGames", E + r"\XboxGames.off")
    try: os.remove(r"C:\.GamingRoot")
    except OSError: pass
    for f in (r"\_internal\msvcp140.dll.off",):
        d = os.path.dirname(EXE) + f
        if os.path.exists(d): os.rename(d, d[:-4])


def jouer(nom, etapes, code, journal, prepa=None, env=None, exe=None, args=(), absent=(), capture=None, garder=None):
    """etapes : [(genre, texte attendu, bouton)] dans l'ordre. journal : textes attendus dans journal.txt."""
    if CHOIX and nom.split()[0] not in CHOIX: return
    menage()
    local = garder or os.path.join(E, "local", nom.split()[0])
    if not garder: shutil.rmtree(local, ignore_errors=True)
    os.makedirs(local, exist_ok=True)
    if prepa: prepa(local)
    e = dict(os.environ, LOCALAPPDATA=local); e.pop("OW_JEU", None); e.update(env or {})
    cap = os.path.join(OUT, capture or nom.split()[0] + "_capture.png")     # toujours : sinon le fond tourne sans fin
    cmd = [exe or EXE, "--fenetre", "800x225"] + (["--capture", cap, "700"] if cap else []) + list(args)
    note(f"\n=== {nom}"); t0 = time.time()
    p = subprocess.Popen(cmd, env=e)
    reste, vus, pb, photo_prog = list(etapes), set(), [], False
    while p.poll() is None and time.time() - t0 < 300:
        for h, genre, texte in dialogues(p.pid):
            if genre == "progression":
                if not photo_prog and time.time() - t0 > 6: photo(nom.split()[0] + "_progression.png"); photo_prog = True
                continue
            if h in vus: continue
            vus.add(h); time.sleep(3.0 if genre == "dossier" else 0.8)
            n = len(etapes) - len(reste) + 1
            photo(f"{nom.split()[0]}_{n}_{genre}.png")
            note(f"  boîte {n} ({genre}) : {texte[:90].replace(chr(10), ' | ')}")
            if not reste: pb.append(f"boîte inattendue : {texte[:80]}"); p.kill(); break
            g, attendu, bouton = reste.pop(0)
            if g != genre or attendu not in texte:
                pb.append(f"attendu « {attendu} » ({g}), vu ({genre}) : {texte[:80]}"); p.kill(); break
            u32.SendMessageW(u32.GetDlgItem(h, bouton), 0x00F5, 0, 0)        # BM_CLICK
            fin = time.time() + 10
            while u32.IsWindow(h) and u32.IsWindowVisible(h) and time.time() < fin: time.sleep(0.1)
        time.sleep(0.25)
    if p.poll() is None: p.kill(); pb.append("pas terminé en 300 s")
    time.sleep(0.5)
    try: j = open(os.path.join(local, "OuterWildsWallpaper", "journal.txt"), encoding="utf-8", errors="replace").read()
    except OSError: j = ""
    if reste: pb.append("boîtes jamais vues : " + ", ".join(a for _, a, _ in reste))
    if p.returncode != code: pb.append(f"code de sortie {p.returncode}, attendu {code}")
    pb += [f"journal sans « {t} »" for t in journal if t not in j]
    pb += [f"journal avec « {t} »" for t in absent if t in j]
    if code == 0 and not os.path.isfile(cap.replace(".png", "_0.png")) and not os.path.isfile(cap): pb.append("pas de capture")
    pret = os.path.isfile(os.path.join(local, "OuterWildsWallpaper", "assets", "pret.json"))
    if (code == 0) != pret: pb.append(f"pret.json {'présent' if pret else 'absent'}")
    note(f"  durée {time.time() - t0:.0f} s, code {p.returncode}")
    for l in j.splitlines()[-25:]: note("    | " + l)
    note(("[OK] " if not pb else "[ÉCHEC] ") + nom + "".join("\n     - " + x for x in pb))
    bilan.append((nom, not pb))
    menage()


def xbox_gamingroot(_):
    open(r"C:\.GamingRoot", "wb").write(b"RGBX\x01\x00\x00\x00" + r"essais\JeuxXbox".encode("utf-16-le") + b"\0\0")


def xbox_defaut(_):
    os.rename(E + r"\XboxGames.off", r"C:\XboxGames")


def xbox_store(local):
    os.makedirs(os.path.join(local, "Packages", PACKAGES), exist_ok=True)


def epic(_):
    os.makedirs(MANIFESTES, exist_ok=True)
    json.dump(dict(DisplayName="Autre jeu", InstallLocation=r"C:\rien"), open(os.path.join(MANIFESTES, "A.item"), "w"))
    json.dump(dict(DisplayName="Outer Wilds", InstallLocation=E + "\\Jeux Épic\\OuterWilds"),
              open(os.path.join(MANIFESTES, "B.item"), "w", encoding="utf-8"))


def sans_msvcp(_):
    d = os.path.dirname(EXE) + r"\_internal\msvcp140.dll"
    os.rename(d, d + ".off")


INTROUVABLE, QUESTION = "je ne la trouve pas", "Echoes of the Eye"
# S11 / S12 : à lancer avec WINEDLLOVERRIDES=msvcp140=n dans l'environnement de Wine (comme un Windows sans
# Visual C++ : seule la DLL livrée avec le programme compte). Sans cela ils sont sautés.
NATIF = "msvcp140=n" in os.environ.get("WINEDLLOVERRIDES", "")
if not NATIF: CHOIX = CHOIX or [f"S{i:02d}" for i in range(1, 14) if i not in (11, 12)]

jouer("S01 jeu introuvable puis Annuler", [("message", INTROUVABLE, ANNULER)], 1, ["préparation abandonnée"])
jouer("S02 introuvable, mauvais dossier, bon dossier, avec l'extension",
      [("message", INTROUVABLE, OK), ("dossier", "", OK), ("message", "ne contient pas Outer Wilds", OK),
       ("message", INTROUVABLE, OK), ("dossier", "", OK), ("message", QUESTION, OUI)],
      0, ["jeu : " + JEU, "extraction :"], env=dict(OW_TEST_DOSSIER=r"C:\windows;" + JEU), capture="S02_avec_extension.png")
jouer("S03 second lancement : plus aucune question", [], 0, ["démarrage, assets"], capture="S03_second.png",
      garder=os.path.join(E, "local", "S02"))
jouer("S04 Steam trouvé par le registre, jeu dans une 2e bibliothèque, sans l'extension",
      [("message", QUESTION, NON)], 0, ["jeu : " + JEU], prepa=lambda _: reg_steam(E + r"\FauxSteam"),
      capture="S04_sans_extension.png")
jouer("S05 Epic trouvé par son manifeste (dossier avec accent et espace)",
      [("message", QUESTION, NON)], 0, ["jeu : " + E + "\\Jeux Épic\\OuterWilds"], prepa=epic, capture="S05_epic.png")
jouer("S06 Game Pass (dossier .GamingRoot) : message clair puis Annuler",
      [("message", "N'EST PAS PRISE EN CHARGE", ANNULER)], 1, ["version Xbox / Game Pass détectée", "préparation abandonnée"],
      prepa=xbox_gamingroot)
jouer("S07 Game Pass (C:\\XboxGames) : message, puis on choisit quand même le dossier Xbox : refusé",
      [("message", "N'EST PAS PRISE EN CHARGE", OK), ("dossier", "", OK), ("message", "Ce dossier est une copie Xbox", OK),
       ("message", INTROUVABLE, ANNULER)], 1, ["dossier Xbox / Game Pass refusé"], absent=["jeu : "],
      prepa=xbox_defaut, env=dict(OW_TEST_DOSSIER=r"C:\XboxGames\Outer Wilds\Content"))
jouer("S08 Game Pass (paquet du Microsoft Store) : message clair",
      [("message", "N'EST PAS PRISE EN CHARGE", ANNULER)], 1, ["version Xbox / Game Pass détectée"], prepa=xbox_store)
jouer("S09 Game Pass installé MAIS copie Steam présente : Steam est utilisé, pas de message Xbox",
      [("message", QUESTION, NON)], 0, ["jeu : " + JEU], absent=["Xbox"],
      prepa=lambda l: (xbox_defaut(l), reg_steam(E + r"\FauxSteam")), capture="S09.png")
jouer("S10 jeu incomplet : message d'échec avec le nombre de fichiers",
      [("message", QUESTION, NON), ("message", "La préparation a échoué (", OK)], 1, ["raté :"],
      env=dict(OW_JEU=E + r"\Incomplet"))
jouer("S11 PC sans Visual C++ : la DLL livrée suffit",
      [("message", QUESTION, NON)], 0, ["extraction :"], env=dict(OW_JEU=JEU), capture="S11.png")
jouer("S12 PC sans Visual C++ et DLL retirée : message qui dit quoi installer",
      [("message", "Visual C++ Redistributable", OK)], 1, ["msvcp140.dll introuvable"],
      prepa=sans_msvcp, env=dict(OW_JEU=JEU))
shutil.rmtree(E + "\\local\\Hélène Dupré", ignore_errors=True)
ACCENT = E + "\\Téléchargements\\Fond d'écran Outer Wilds (1)\\OuterWildsWallpaper\\OuterWildsWallpaper.exe"
if os.path.isfile(ACCENT):
    jouer("S13 exe lancé depuis un dossier avec accents, espaces, apostrophe ; profil avec accent",
          [("message", QUESTION, OUI)], 0, ["extraction :"], exe=ACCENT, env=dict(OW_JEU=JEU), capture="S13.png",
          garder=E + "\\local\\Hélène Dupré")

note(f"\n{sum(ok for _, ok in bilan)}/{len(bilan)} scénarios réussis")
open(os.path.join(OUT, "fini.txt"), "w").write("fini")
