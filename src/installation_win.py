"""Installation sous Windows : ce que le fond d'écran propose de mettre en place tout seul.

- Premier lancement depuis un dossier quelconque (Téléchargements…) : copie dans
  %LOCALAPPDATA%\\Programs\\OuterWildsWallpaper, raccourci dans le menu Démarrer, entrée dans
  « Applications installées » (pour désinstaller), puis démarrage avec Windows si la personne le veut.
- Visual C++ Redistributable absent : téléchargement chez Microsoft et installation (Windows demande l'accord).
- Autre fond animé ouvert (Wallpaper Engine, Lively) : il prend la même place derrière les icônes ;
  on propose de le fermer et de ne plus le lancer avec Windows.
- --desinstaller : retire tout (lancé depuis « Applications installées » ou le menu de l'icône).

Rien n'est fait sans demander. Essais : OW_INSTALLATION=0 (ou OW_PREP_AUTO=1, OW_TEST) = aucune question.
"""
import ctypes, json, os, shutil, subprocess, sys, tempfile, time, traceback, urllib.request
from ctypes import wintypes as W

TITRE = "Fond d'écran Outer Wilds"
NOM = "OuterWildsWallpaper"
FROZEN = getattr(sys, "frozen", False)
BASE = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
LOCAL = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
DATA = os.path.join(LOCAL, NOM)
DOSSIER = os.path.join(LOCAL, "Programs", NOM)                  # où l'appli est installée
EXE = os.path.join(DOSSIER, NOM + ".exe")
MENU = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs", "Fond d'écran Outer Wilds.lnk")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\\" + NOM
VCREDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
SILENCE = (os.environ.get("OW_INSTALLATION") == "0" or os.environ.get("OW_PREP_AUTO") == "1"
           or bool(os.environ.get("OW_TEST")))

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32.MessageBoxW.restype, u32.MessageBoxW.argtypes = ctypes.c_int, [W.HWND, W.LPCWSTR, W.LPCWSTR, W.UINT]
MB_OK, MB_YESNO, MB_ERR, MB_INFO, MB_QUESTION, MB_WARN, MB_TOP = 0, 4, 0x10, 0x40, 0x20, 0x30, 0x40000
IDYES = 6
CREATE_NO_WINDOW = 0x08000000


def demande(texte, style=MB_YESNO | MB_QUESTION):
    print("question :", texte.replace("\n", " | "), flush=True)
    if SILENCE:
        return None
    r = u32.MessageBoxW(None, texte, TITRE, style | MB_TOP)
    print("réponse :", "oui" if r == IDYES else r, flush=True)
    return r


def oui(texte):
    return demande(texte) == IDYES


def info(texte, style=MB_OK | MB_INFO):
    demande(texte, style)


# ------------------------------------------------------------------ réglages partagés avec wallpaper_win
REGLAGES = os.path.join(DATA, "reglages.json")


def lire_reglages():
    try:
        return json.load(open(REGLAGES, encoding="utf-8"))
    except Exception:
        return {}


def ecrire_reglage(**kv):
    r = lire_reglages(); r.update(kv)
    try:
        os.makedirs(DATA, exist_ok=True)
        json.dump(r, open(REGLAGES, "w", encoding="utf-8"))
    except OSError:
        traceback.print_exc()


# ------------------------------------------------------------------ démarrage avec Windows
def commande(exe=None):
    if exe is None:
        exe = sys.executable
    return f'"{exe}"' if FROZEN or exe.lower().endswith(".exe") and not exe.lower().endswith("python.exe") \
        else f'"{sys.executable}" "{os.path.abspath(__file__).replace("installation_win.py", "wallpaper_win.py")}"'


def demarrage_windows(activer=None, exe=None):
    """Lance le fond à l'ouverture de session (clé Run). Sans argument : état actuel."""
    import winreg
    cmd = commande(exe)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        if activer is True:
            winreg.SetValueEx(k, NOM, 0, winreg.REG_SZ, cmd)
        elif activer is False:
            try:
                winreg.DeleteValue(k, NOM)
            except FileNotFoundError:
                pass
        try:
            return winreg.QueryValueEx(k, NOM)[0] == cmd
        except FileNotFoundError:
            return False


# ------------------------------------------------------------------ installation dans un dossier fixe
def est_installe_ici():
    return os.path.normcase(os.path.abspath(BASE)) == os.path.normcase(os.path.abspath(DOSSIER))


def _raccourci(lnk, cible, dossier, icone):
    """Raccourci .lnk par l'objet COM WScript.Shell (présent sur tous les Windows)."""
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:OW_LNK);"
          "$s.TargetPath=$env:OW_CIBLE;$s.WorkingDirectory=$env:OW_DOSSIER;$s.IconLocation=$env:OW_ICONE;"
          "$s.Description='Fond d''écran animé Outer Wilds';$s.Save()")
    env = dict(os.environ, OW_LNK=lnk, OW_CIBLE=cible, OW_DOSSIER=dossier, OW_ICONE=icone)
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   env=env, creationflags=CREATE_NO_WINDOW, timeout=60, check=True)


def _taille(d):
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs)


def _version():
    try:
        return json.load(open(os.path.join(BASE, "version.json"), encoding="utf-8")).get("version", "1")
    except Exception:
        return "1"


def installer():
    """Copie l'appli dans DOSSIER, raccourci, entrée « Applications installées ». Renvoie True si fait."""
    import winreg
    print(f"installation : {BASE} -> {DOSSIER}", flush=True)
    _arreter([NOM + ".exe"], sauf=os.getpid())               # version installée en cours : on la remplace
    if os.path.isdir(DOSSIER):
        shutil.rmtree(DOSSIER, ignore_errors=True)            # ancienne version (le fond est arrêté : mutex)
    shutil.copytree(BASE, DOSSIER, dirs_exist_ok=True)
    ico = os.path.join(DOSSIER, "outer-wilds.ico")
    try:
        os.makedirs(os.path.dirname(MENU), exist_ok=True)
        _raccourci(MENU, EXE, DOSSIER, ico if os.path.exists(ico) else EXE)
    except Exception:
        traceback.print_exc()
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            for nom, val in (("DisplayName", TITRE), ("DisplayIcon", ico if os.path.exists(ico) else EXE),
                             ("DisplayVersion", _version()), ("Publisher", "Projet de fan (non officiel)"),
                             ("InstallLocation", DOSSIER), ("UninstallString", f'"{EXE}" --desinstaller'),
                             ("QuietUninstallString", f'"{EXE}" --desinstaller --silencieux')):
                winreg.SetValueEx(k, nom, 0, winreg.REG_SZ, val)
            winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, _taille(DOSSIER) // 1024)
    except Exception:
        traceback.print_exc()
    return os.path.isfile(EXE)


def _ecrans_pour_fenetre(reg):
    """[(identifiant, texte, coché)] pour la section Écrans (vide s'il n'y a qu'un écran)."""
    import ecrans_win, dialogue_win
    mons = ecrans_win.moniteurs()
    ecrans = ecrans_win.decrire(mons)
    if len(ecrans) < 2:
        return [], ecrans
    ex = ecrans_win.exclus(reg)
    return [dialogue_win.Ecran(ident, nom, f"{m[2]} × {m[3]}", m[:4], not (ident in ex or gdi in ex))
            for m, (gdi, nom, ident, texte) in zip(mons, ecrans)], ecrans


def _appliquer_ecrans(choix, ecrans):
    """Choix de la fenêtre -> liste « ecrans_exclus » (jamais tous : on garderait alors tout)."""
    liste = [{"nom": nom, "id": ident} for gdi, nom, ident, texte in ecrans if not choix.get(ident, True)]
    return [] if len(liste) >= len(ecrans) else liste


def premier_lancement():
    """À appeler au tout début. Une seule fenêtre : installation, démarrage avec Windows, écrans, autres fonds.
    Peut relancer le programme depuis le dossier d'installation (et quitter)."""
    if not FROZEN or SILENCE:
        return
    reg = lire_reglages()
    ici = est_installe_ici()
    deja = os.path.isfile(EXE)
    if reg.get("assistant_vu") and (ici or not deja):
        return                                      # déjà réglé : on démarre sans rien demander
    import dialogue_win
    ecrans_f, ecrans = _ecrans_pour_fenetre(reg)
    try:
        autres = autres_fonds()
    except Exception:
        autres = []
    # lancé depuis un autre dossier (Téléchargements…) = on installe (ou on met à jour la version installée)
    a_installer = not ici
    try:
        actuel = demarrage_windows(exe=EXE)
    except Exception:
        actuel = False
    sous_titre = None
    if a_installer:
        sous_titre = ("Mise à jour de la version installée sur ce PC." if deja else
                      "Installation : menu Démarrer, désinstallation dans Paramètres.")
    choix = dialogue_win.fenetre(titre_bouton="Installer" if a_installer else "Continuer", sous_titre=sous_titre,
                                 demarrage=actuel or not reg.get("assistant_vu"), ecrans=ecrans_f, autres=autres)
    print("assistant :", choix, flush=True)
    if choix is None:                               # Annuler : on ne lance rien
        os._exit(0)
    if choix["autres"]:
        fermer_autres(autres)
    elif autres:
        ecrire_reglage(autres_fonds="garder")
    ecrire_reglage(ecrans_exclus=_appliquer_ecrans(choix["ecrans"], ecrans), assistant_vu=True)
    installe = ici
    if a_installer:
        try:
            installe = installer()
        except Exception as e:
            traceback.print_exc()
            info(f"L'installation a échoué ({e}).\n\nLe fond va fonctionner depuis ce dossier.", MB_OK | MB_WARN)
            installe = False
    ecrire_reglage(installation_refusee=not installe)
    exe_final = EXE if installe else sys.executable
    try:
        print("démarrage avec Windows :", demarrage_windows(bool(choix["demarrage"]), exe=exe_final), flush=True)
    except Exception:
        traceback.print_exc()
    if installe and not ici:
        relancer(EXE)


def fenetre_reglages(reg):
    """Icône près de l'horloge > Réglages… Renvoie la nouvelle liste « ecrans_exclus », ou None si annulé."""
    import dialogue_win
    ecrans_f, ecrans = _ecrans_pour_fenetre(reg)
    try:
        actuel = demarrage_windows()
    except Exception:
        actuel = None
    choix = dialogue_win.fenetre(titre_bouton="Enregistrer", sous_titre="Réglages du fond d'écran.",
                                 demarrage=actuel, ecrans=ecrans_f)
    print("réglages :", choix, flush=True)
    if choix is None:
        return None
    if actuel is not None and choix["demarrage"] != actuel:
        try:
            print("démarrage avec Windows :", demarrage_windows(bool(choix["demarrage"])), flush=True)
        except Exception:
            traceback.print_exc()
    return _appliquer_ecrans(choix["ecrans"], ecrans)


def relancer(exe):
    print(f"relance depuis {exe}", flush=True)
    subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True)
    os._exit(0)


# ------------------------------------------------------------------ désinstallation
def desinstaller(silencieux=False):
    global SILENCE
    if silencieux:
        SILENCE = True
    if not silencieux and not oui("Désinstaller le fond d'écran Outer Wilds ?\n\n"
                                  "Le programme, son raccourci et son démarrage avec Windows seront retirés."):
        return
    import winreg
    _arreter([NOM + ".exe"], sauf=os.getpid())
    try:
        demarrage_windows(False)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                winreg.DeleteValue(k, NOM)
            except FileNotFoundError:
                pass
    except Exception:
        traceback.print_exc()
    for f in (MENU,):
        try:
            os.remove(f)
        except OSError:
            pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    garder = silencieux or not oui("Supprimer aussi les fichiers refaits depuis le jeu (environ 250 Mo) ?\n\n"
                                   f"{DATA}\n\nNon : ils resservent si vous réinstallez.")
    # le dossier du programme ne peut pas s'effacer pendant qu'il tourne : un petit cmd s'en charge après
    cibles = [DOSSIER] + ([] if garder else [DATA])
    cmd = "timeout /t 3 /nobreak >nul & " + " & ".join(f'rmdir /s /q "{c}"' for c in cibles)
    subprocess.Popen(["cmd", "/c", cmd], creationflags=CREATE_NO_WINDOW, close_fds=True, cwd=tempfile.gettempdir())
    if not silencieux:
        info("Le fond d'écran Outer Wilds est désinstallé.")
    os._exit(0)


# ------------------------------------------------------------------ processus (sans dépendance)
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                ("szExeFile", W.WCHAR * 260)]


def processus():
    """[(pid, nom de l'exe)] de tous les processus."""
    k32.CreateToolhelp32Snapshot.restype = W.HANDLE
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    out = []
    if not snap or snap == W.HANDLE(-1).value:
        return out
    e = PROCESSENTRY32W(); e.dwSize = ctypes.sizeof(e)
    ok = k32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        out.append((e.th32ProcessID, e.szExeFile))
        ok = k32.Process32NextW(snap, ctypes.byref(e))
    k32.CloseHandle(snap)
    return out


def _arreter(noms, sauf=None):
    noms = {n.lower() for n in noms}
    k32.OpenProcess.restype = W.HANDLE
    for pid, nom in processus():
        if nom.lower() in noms and pid != sauf:
            h = k32.OpenProcess(0x0001 | 0x00100000, False, pid)        # PROCESS_TERMINATE | SYNCHRONIZE
            if h:
                k32.TerminateProcess(h, 0)
                k32.WaitForSingleObject(h, 5000)
                k32.CloseHandle(h)


# ------------------------------------------------------------------ autres fonds animés
AUTRES = {   # nom affiché : (exe à fermer, valeurs de la clé Run qui les relancent)
    "Wallpaper Engine": (["wallpaper32.exe", "wallpaper64.exe", "webwallpaper32.exe", "ui32.exe"],
                         ["WallpaperEngine", "Wallpaper Engine"]),
    "Lively Wallpaper": (["Lively.exe", "Lively.UI.WinUI.exe", "Lively.Watchdog.exe", "Livelywpf.exe"],
                         ["Lively", "Lively Wallpaper", "livelywpf"]),
}


def autres_fonds():
    """Noms des autres fonds animés ouverts."""
    ouverts = {n.lower() for _, n in processus()}
    return [nom for nom, (exes, _) in AUTRES.items() if any(e.lower() in ouverts for e in exes)]


def verifier_autres_fonds():
    """Un autre fond animé tient déjà la place derrière les icônes : on propose de le fermer."""
    if SILENCE:
        return
    try:
        trouves = autres_fonds()
    except Exception:
        traceback.print_exc(); return
    if not trouves:
        return
    print("autres fonds animés ouverts :", ", ".join(trouves), flush=True)
    if lire_reglages().get("autres_fonds") == "garder":
        return
    import dialogue_win
    choix = dialogue_win.fenetre(titre_bouton="Continuer", sous_titre="Un autre fond d'écran animé est ouvert.",
                                 autres=trouves)
    if choix is None:
        return
    if choix["autres"]:
        fermer_autres(trouves)
    else:
        ecrire_reglage(autres_fonds="garder")


def fermer_autres(trouves):
    """Ferme ces fonds animés et retire leur lancement avec Windows (clé Run)."""
    if not trouves:
        return
    import winreg
    for nom in trouves:
        exes, cles = AUTRES[nom]
        _arreter(exes)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                for c in cles:
                    try:
                        print(f"démarrage de {nom} retiré : {winreg.QueryValueEx(k, c)[0]}", flush=True)
                        winreg.DeleteValue(k, c)
                    except FileNotFoundError:
                        pass
        except OSError:
            traceback.print_exc()
    time.sleep(1.0)     # Explorer remet le bureau en ordre après leur départ


# ------------------------------------------------------------------ Visual C++ Redistributable
def vcredist_present():
    try:
        ctypes.WinDLL("msvcp140.dll"); ctypes.WinDLL("vcruntime140.dll")
        return True
    except OSError:
        return False


def installer_vcredist():
    """Télécharge et installe Visual C++ 2015-2022 (x64). True si c'est fait."""
    if SILENCE:
        return False
    if not oui("Il manque un composant de Windows : « Microsoft Visual C++ Redistributable 2015-2022 (x64) ».\n\n"
               "Le télécharger chez Microsoft (25 Mo) et l'installer maintenant ?\n"
               "Windows vous demandera l'autorisation."):
        return False
    chemin = os.path.join(tempfile.gettempdir(), "vc_redist.x64.exe")
    try:
        print("téléchargement de", VCREDIST_URL, flush=True)
        with urllib.request.urlopen(VCREDIST_URL, timeout=120) as r, open(chemin, "wb") as f:
            shutil.copyfileobj(r, f)
        code = executer_admin(chemin, "/install /quiet /norestart")
        print("vc_redist :", code, flush=True)
        return code in (0, 1638, 3010)      # fait / déjà plus récent / redémarrage conseillé
    except Exception as e:
        traceback.print_exc()
        info(f"L'installation automatique a échoué ({e}).\n\nInstallez-le depuis\n{VCREDIST_URL}\npuis relancez.",
             MB_OK | MB_ERR)
        return False


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("fMask", W.ULONG), ("hwnd", W.HWND), ("lpVerb", W.LPCWSTR),
                ("lpFile", W.LPCWSTR), ("lpParameters", W.LPCWSTR), ("lpDirectory", W.LPCWSTR), ("nShow", ctypes.c_int),
                ("hInstApp", W.HINSTANCE), ("lpIDList", ctypes.c_void_p), ("lpClass", W.LPCWSTR), ("hkeyClass", W.HKEY),
                ("dwHotKey", W.DWORD), ("hIcon", W.HANDLE), ("hProcess", W.HANDLE)]


def executer_admin(exe, params):
    """Lance `exe` avec élévation (fenêtre d'accord de Windows), attend la fin, renvoie le code de sortie."""
    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(sei)
    sei.fMask = 0x40                         # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb, sei.lpFile, sei.lpParameters, sei.nShow = "runas", exe, params, 0
    sh = ctypes.WinDLL("shell32")
    sh.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    if not sh.ShellExecuteExW(ctypes.byref(sei)):
        raise OSError(f"lancement refusé ({ctypes.get_last_error() or 'accord refusé'})")
    k32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
    code = W.DWORD()
    k32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    k32.CloseHandle(sei.hProcess)
    return code.value
