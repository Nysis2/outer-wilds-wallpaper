"""Premier lancement sous Windows : fabrique le dossier « assets » à partir de la copie du jeu
de la personne (ow_extract + recette.json), avec une petite fenêtre de progression.

Rien du jeu n'est livré avec le fond d'écran : seulement la recette (noms, numéros d'objets,
empreintes) et des données chiffrées (positions, orbites, réglages des matériaux) dans « donnees ».

Essais sans fenêtre : OW_PREP_AUTO=1 (pas de questions ; extension = OW_DLC, non par défaut),
OW_JEU=dossier du jeu. OW_TEST_DOSSIER=dossiers présélectionnés dans le sélecteur, séparés par « ; » (pilote de test).
"""
import ctypes, glob, json, os, re, shutil, sys, threading, time, traceback
from ctypes import wintypes as W

VERSION = 1          # à augmenter quand la recette change : la préparation est alors refaite
TITRE = "Fond d'écran Outer Wilds"
AUTO = os.environ.get("OW_PREP_AUTO") == "1"

u32 = ctypes.WinDLL("user32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32")
sh32 = ctypes.WinDLL("shell32")
ole32 = ctypes.WinDLL("ole32")
LRESULT = ctypes.c_ssize_t


def _fn(dll, name, res, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = res, list(args)
    return f


MessageBoxW = _fn(u32, "MessageBoxW", ctypes.c_int, W.HWND, W.LPCWSTR, W.LPCWSTR, W.UINT)
CreateWindowExW = _fn(u32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
DestroyWindow = _fn(u32, "DestroyWindow", W.BOOL, W.HWND)
SendMessageW = _fn(u32, "SendMessageW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
SetWindowTextW = _fn(u32, "SetWindowTextW", W.BOOL, W.HWND, W.LPCWSTR)
PeekMessageW = _fn(u32, "PeekMessageW", W.BOOL, ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT)
TranslateMessage = _fn(u32, "TranslateMessage", W.BOOL, ctypes.POINTER(W.MSG))
DispatchMessageW = _fn(u32, "DispatchMessageW", LRESULT, ctypes.POINTER(W.MSG))
GetSystemMetrics = _fn(u32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
GetStockObject = _fn(g32, "GetStockObject", W.HANDLE, ctypes.c_int)
SetForegroundWindow = _fn(u32, "SetForegroundWindow", W.BOOL, W.HWND)


class BROWSEINFOW(ctypes.Structure):
    _fields_ = [("hwndOwner", W.HWND), ("pidlRoot", ctypes.c_void_p), ("pszDisplayName", W.LPWSTR),
                ("lpszTitle", W.LPCWSTR), ("ulFlags", W.UINT), ("lpfn", ctypes.c_void_p),
                ("lParam", W.LPARAM), ("iImage", ctypes.c_int)]


SHBrowseForFolderW = _fn(sh32, "SHBrowseForFolderW", ctypes.c_void_p, ctypes.POINTER(BROWSEINFOW))
ILCreateFromPathW = _fn(sh32, "ILCreateFromPathW", ctypes.c_void_p, W.LPCWSTR)
SHGetPathFromIDListW = _fn(sh32, "SHGetPathFromIDListW", W.BOOL, ctypes.c_void_p, W.LPWSTR)
CoTaskMemFree = _fn(ole32, "CoTaskMemFree", None, ctypes.c_void_p)

MB_OK, MB_OKCANCEL, MB_YESNO, MB_ERR, MB_INFO, MB_QUESTION, MB_DEFBUTTON2, MB_TOP = 0, 1, 4, 0x10, 0x40, 0x20, 0x100, 0x40000
IDOK, IDYES = 1, 6


def message(texte, style=MB_OK | MB_INFO):
    print("message :", texte.replace("\n", " | "), flush=True)
    if AUTO: return IDOK
    return MessageBoxW(None, texte, TITRE, style | MB_TOP)


# ------------------------------------------------------------------ où est le jeu ?
def donnees_du_jeu(dossier):
    """Dossier OuterWilds_Data valide à partir d'un dossier choisi (le jeu, ou OuterWilds_Data lui-même)."""
    if not dossier: return None
    for d in (dossier, os.path.join(dossier, "OuterWilds_Data"), os.path.join(dossier, "Outer Wilds", "OuterWilds_Data")):
        if os.path.isfile(os.path.join(d, "sharedassets1.assets")) and os.path.isfile(os.path.join(d, "sharedassets0.assets")):
            return d
    return None


def _steam():
    import winreg
    racines = []
    for cle, sous, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                           (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                           (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(cle, sous) as k: racines.append(winreg.QueryValueEx(k, val)[0])
        except OSError: pass
    racines.append(r"C:\Program Files (x86)\Steam")
    bibs = []
    for r in racines:
        bibs.append(r)
        try:
            txt = open(os.path.join(r, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace").read()
            bibs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', txt)]
        except OSError: pass
    return [os.path.join(b, "steamapps", "common", "Outer Wilds") for b in bibs]


def _epic():
    out = []
    base = os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Epic", "EpicGamesLauncher", "Data", "Manifests")
    for f in glob.glob(os.path.join(base, "*.item")):
        try:
            m = json.load(open(f, encoding="utf-8", errors="replace"))
            if "outer wilds" in str(m.get("DisplayName", "")).lower(): out.append(m.get("InstallLocation"))
        except Exception: pass
    return out


# ------------------------------------------------------------------ version Xbox / Game Pass (non prise en charge)
def _disques():
    k32 = ctypes.WinDLL("kernel32")
    k32.GetDriveTypeW.argtypes = [W.LPCWSTR]
    bits = k32.GetLogicalDrives()
    return [f"{chr(65 + i)}:\\" for i in range(26) if bits >> i & 1 and k32.GetDriveTypeW(f"{chr(65 + i)}:\\") == 3]   # disques fixes


def _dossier_xbox(racine):
    """Dossier des jeux Xbox d'un disque : écrit dans le fichier .GamingRoot (« XboxGames » par défaut)."""
    try:
        b = open(os.path.join(racine, ".GamingRoot"), "rb").read(600)
        if b[:4] == b"RGBX":
            nom = b[8:].decode("utf-16-le", "ignore").split("\0")[0].strip("\\/")
            if nom: return os.path.join(racine, nom)
    except OSError: pass
    return os.path.join(racine, "XboxGames")


def game_pass():
    """Où Outer Wilds est installé en version Xbox / Microsoft Store / Game Pass (None s'il ne l'est pas)."""
    try:
        for r in _disques():
            d = os.path.join(_dossier_xbox(r), "Outer Wilds")
            if os.path.isdir(d): return d
        for d in glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages", "*OuterWilds*")):
            if os.path.isdir(d): return "Microsoft Store (" + os.path.basename(d).split("_")[0] + ")"
    except Exception: traceback.print_exc()
    return None


def est_xbox(dossier):
    """Le dossier choisi est-il une copie Xbox / Game Pass ?"""
    d = os.path.abspath(dossier); bas = d.lower().replace("/", "\\") + "\\"
    if "\\windowsapps\\" in bas or "\\xboxgames\\" in bas: return True
    for _ in range(4):
        for sous in ("", "Content"):
            for f in ("MicrosoftGame.config", "appxmanifest.xml"):
                if os.path.isfile(os.path.join(d, sous, f)): return True
        d = os.path.dirname(d)
    return False


XBOX = ("Outer Wilds est installé sur ce PC en version Xbox / Game Pass :\n{ou}\n\n"
        "CETTE VERSION N'EST PAS PRISE EN CHARGE.\n"
        "Le fond d'écran ne peut se construire qu'à partir de la version Steam ou Epic Games du jeu "
        "(les fichiers de la version Xbox sont verrouillés).\n\n"
        "OK : indiquer le dossier d'une copie Steam ou Epic du jeu.\nAnnuler : quitter.")
XBOX_DOSSIER = ("Ce dossier est une copie Xbox / Game Pass d'Outer Wilds.\n\n"
                "CETTE VERSION N'EST PAS PRISE EN CHARGE.\n"
                "Le fond d'écran ne peut se construire qu'à partir de la version Steam ou Epic Games du jeu.")
VCREDIST = ("Il manque un composant de Windows sur ce PC : « Microsoft Visual C++ Redistributable 2015-2022 (x64) ».\n\n"
            "Installez-le depuis\nhttps://aka.ms/vs/17/release/vc_redist.x64.exe\npuis relancez le fond d'écran.")


def _vcredist(relancer=False):
    """Visual C++ manque : on propose de l'installer (installation_win). True si on peut continuer tout de suite."""
    try:
        import installation_win
        fait = installation_win.installer_vcredist()
    except Exception:
        traceback.print_exc(); fait = False
    if not fait:
        message(VCREDIST, MB_OK | MB_ERR); return False
    if not relancer:
        try: ctypes.WinDLL("msvcp140.dll"); return True
        except OSError: pass
    message("Visual C++ est installé. Relancez le fond d'écran pour terminer la préparation.", MB_OK | MB_INFO)
    return False


def trouver_jeu():
    cands = [os.environ.get("OW_JEU")]
    for f in (_steam, _epic):
        try: cands += f()
        except Exception: traceback.print_exc()
    for c in cands:
        d = donnees_du_jeu(c)
        if d: return d
    return None


_DEPARTS = [d for d in os.environ.get("OW_TEST_DOSSIER", "").split(";") if d]     # pilote de test : un dossier par ouverture


def choisir_dossier():
    ole32.OleInitialize(None)
    buf = ctypes.create_unicode_buffer(1024)
    depart = _DEPARTS.pop(0) if _DEPARTS else None
    # pilote de test : le sélecteur s'ouvre avec le dossier voulu pour racine (déjà sélectionné, OK le renvoie).
    # Présélectionner un dossier profond (BFFM_SETSELECTION) ne marche pas sous Wine : il retombe sur le Bureau.
    racine = ILCreateFromPathW(depart) if depart else None
    bi = BROWSEINFOW(None, racine, ctypes.cast(buf, W.LPWSTR), "Dossier où Outer Wilds est installé (celui qui contient OuterWilds.exe)", 0x1 | 0x40,
                     None, 0, 0)
    pidl = SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl: return None
    ok = SHGetPathFromIDListW(pidl, buf); CoTaskMemFree(pidl)
    return buf.value if ok else None


# ------------------------------------------------------------------ fenêtre de progression
class Progression:
    def __init__(self):
        self.h = None
        if AUTO: return
        try: ctypes.WinDLL("comctl32").InitCommonControls()
        except Exception: pass
        w, h = 460, 150
        x, y = (GetSystemMetrics(0) - w) // 2, (GetSystemMetrics(1) - h) // 2
        WS_POPUP, WS_CAPTION, WS_VISIBLE, WS_CHILD = 0x80000000, 0x00C00000, 0x10000000, 0x40000000
        self.h = CreateWindowExW(0x8, "#32770", TITRE, WS_POPUP | WS_CAPTION | WS_VISIBLE, x, y, w, h, None, None, None, None)
        self.txt = CreateWindowExW(0, "STATIC", "", WS_CHILD | WS_VISIBLE, 20, 16, w - 50, 40, self.h, None, None, None)
        self.bar = CreateWindowExW(0, "msctls_progress32", "", WS_CHILD | WS_VISIBLE | 0x1, 20, 66, w - 50, 22, self.h, None, None, None)
        SendMessageW(self.txt, 0x30, GetStockObject(17) or 0, 1)       # WM_SETFONT, DEFAULT_GUI_FONT
        SendMessageW(self.bar, 0x406, 0, 1000)                          # PBM_SETRANGE32 0..1000
        SetForegroundWindow(self.h)
        self.texte("Lecture de votre copie d'Outer Wilds…\n(une à deux minutes, une seule fois)")

    def texte(self, t):
        if self.h: SetWindowTextW(self.txt, t)

    def avance(self, f):
        if self.h: SendMessageW(self.bar, 0x402, int(1000 * max(0.0, min(1.0, f))), 0)   # PBM_SETPOS

    def pompe(self):
        if not self.h: return
        m = W.MSG()
        while PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
            TranslateMessage(ctypes.byref(m)); DispatchMessageW(ctypes.byref(m))

    def ferme(self):
        if self.h: DestroyWindow(self.h); self.h = None


# ------------------------------------------------------------------ préparation
def pret(assets):
    try: return json.load(open(os.path.join(assets, "pret.json"), encoding="utf-8")).get("version") == VERSION
    except Exception: return False


def preparer(base, assets):
    """Fabrique `assets`. base = dossier de l'exe (recette.json, donnees/). Retourne True si c'est prêt."""
    if pret(assets): return True
    try: ctypes.WinDLL("msvcp140.dll")          # demandée par les décodeurs de textures ; livrée dans _internal
    except OSError:
        print("msvcp140.dll introuvable (Visual C++ Redistributable absent)", flush=True)
        if not _vcredist(): return False
    jeu = trouver_jeu()
    xbox = None if jeu else game_pass()
    if xbox: print("version Xbox / Game Pass détectée :", xbox, flush=True)
    while jeu is None:
        if AUTO: print("jeu introuvable", flush=True); return False
        if xbox: r = message(XBOX.format(ou=xbox), MB_OKCANCEL | MB_ERR); xbox = None
        else: r = message("Ce fond d'écran se construit à partir de votre propre copie d'Outer Wilds, "
                    "et je ne la trouve pas sur ce PC.\n\n"
                    "OK : indiquer le dossier où le jeu est installé.\nAnnuler : quitter.\n\n"
                    "(La version Xbox / Game Pass ne convient pas : ses fichiers sont verrouillés.)", MB_OKCANCEL | MB_INFO)
        if r != IDOK: return False
        d = choisir_dossier()
        print("dossier choisi :", d, flush=True)
        if d is None: continue
        if est_xbox(d):
            print("dossier Xbox / Game Pass refusé :", d, flush=True); message(XBOX_DOSSIER, MB_OK | MB_ERR); continue
        jeu = donnees_du_jeu(d)
        if jeu is None: message("Ce dossier ne contient pas Outer Wilds (pas de dossier OuterWilds_Data).", MB_OK | MB_ERR)
    print("jeu :", jeu, flush=True)
    if AUTO: dlc = os.environ.get("OW_DLC") == "1"
    else:
        dlc = message("Avez-vous l'extension « Echoes of the Eye » ?\n\n"
                      "Non : le fond ne montre que le jeu de base, sans rien dévoiler de l'extension.",
                      MB_YESNO | MB_QUESTION | MB_DEFBUTTON2) == IDYES
    try: import ow_extract, UnityPy
    except ImportError as ex:
        traceback.print_exc()
        if "DLL" not in str(ex): raise
        _vcredist(relancer=True); return False
    recette = json.load(open(os.path.join(base, "recette.json"), encoding="utf-8"))
    etat = dict(i=0, n=len(recette), fini=False, rates=None, err=None)

    def travail():
        try: etat["rates"] = ow_extract.extraire(jeu, assets, recette, lambda i, n, t: etat.update(i=i, n=n))
        except Exception: etat["err"] = traceback.format_exc()
        etat["fini"] = True
    p = Progression(); t0 = time.time()
    th = threading.Thread(target=travail, daemon=True); th.start()
    while not etat["fini"]:
        p.avance(etat["i"] / max(1, etat["n"])); p.pompe(); time.sleep(0.03)
    p.ferme()
    print(f"extraction : {time.time() - t0:.0f} s", flush=True)
    if etat["err"] or etat["rates"]:
        print(etat["err"] or "", flush=True)
        for e in etat["rates"] or []: print("  raté :", e["out"], e.get("erreur", ""), flush=True)
        n = len(etat["rates"] or [])
        if "DLL load failed" in (etat["err"] or "") + "".join(e.get("erreur", "") for e in etat["rates"] or []):
            _vcredist(relancer=True); return False
        message("La préparation a échoué" + (f" ({n} fichiers sur {len(recette)} ne correspondent pas)" if n else "") + ".\n\n"
                "Votre version d'Outer Wilds est peut-être différente de celle attendue, ou incomplète "
                "(essayez « Vérifier l'intégrité des fichiers » dans Steam).\n\n"
                "Détails dans le journal :\n" + os.path.join(os.path.dirname(assets), "journal.txt"), MB_OK | MB_ERR)
        return False
    src = os.path.join(base, "donnees")
    for d, _, fs in os.walk(src):
        for f in fs:
            dest = os.path.join(assets, os.path.relpath(os.path.join(d, f), src))
            os.makedirs(os.path.dirname(dest), exist_ok=True); shutil.copyfile(os.path.join(d, f), dest)
    json.dump(dict(dlc=dlc), open(os.path.join(assets, "dlc.json"), "w", encoding="utf-8"))
    json.dump(dict(version=VERSION, jeu=jeu, date=time.strftime("%Y-%m-%d %H:%M:%S")),
              open(os.path.join(assets, "pret.json"), "w", encoding="utf-8"))
    return True
