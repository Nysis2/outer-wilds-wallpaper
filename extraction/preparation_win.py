"""Premier lancement sous Windows : fabrique le dossier « assets » à partir de la copie du jeu
de la personne (ow_extract + recette.json), avec une petite fenêtre de progression.

Rien du jeu n'est livré avec le fond d'écran : seulement la recette (noms, numéros d'objets,
empreintes) et des données chiffrées (positions, orbites, réglages des matériaux) dans « donnees ».

Essais sans fenêtre : OW_PREP_AUTO=1 (pas de questions ; extension = OW_DLC, non par défaut),
OW_JEU=dossier du jeu.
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


def trouver_jeu():
    cands = [os.environ.get("OW_JEU")]
    for f in (_steam, _epic):
        try: cands += f()
        except Exception: traceback.print_exc()
    for c in cands:
        d = donnees_du_jeu(c)
        if d: return d
    return None


def choisir_dossier():
    ole32.OleInitialize(None)
    buf = ctypes.create_unicode_buffer(1024)
    bi = BROWSEINFOW(None, None, buf, "Dossier où Outer Wilds est installé (celui qui contient OuterWilds.exe)", 0x1 | 0x40, None, 0, 0)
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
    jeu = trouver_jeu()
    while jeu is None:
        if AUTO: print("jeu introuvable", flush=True); return False
        r = message("Ce fond d'écran se construit à partir de votre propre copie d'Outer Wilds, "
                    "et je ne la trouve pas sur ce PC.\n\n"
                    "OK : indiquer le dossier où le jeu est installé.\nAnnuler : quitter.\n\n"
                    "(La version Xbox / Game Pass ne convient pas : ses fichiers sont verrouillés.)", MB_OKCANCEL | MB_INFO)
        if r != IDOK: return False
        d = choisir_dossier()
        if d is None: continue
        jeu = donnees_du_jeu(d)
        if jeu is None: message("Ce dossier ne contient pas Outer Wilds (pas de dossier OuterWilds_Data).", MB_OK | MB_ERR)
    print("jeu :", jeu, flush=True)
    if AUTO: dlc = os.environ.get("OW_DLC") == "1"
    else:
        dlc = message("Avez-vous l'extension « Echoes of the Eye » ?\n\n"
                      "Non : le fond ne montre que le jeu de base, sans rien dévoiler de l'extension.",
                      MB_YESNO | MB_QUESTION | MB_DEFBUTTON2) == IDYES
    import ow_extract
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
