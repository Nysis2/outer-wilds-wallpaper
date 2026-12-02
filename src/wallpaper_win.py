"""Fond d'écran animé Outer Wilds pour Windows (10 et 11) : même moteur que la version
Linux (wallpaper.py), seule la partie fenêtre change.

- Une fenêtre OpenGL par écran, glissée derrière les icônes du bureau (astuce « WorkerW »,
  celle de Wallpaper Engine / Lively), quel que soit le nombre d'écrans.
  Les écrans sont rangés de gauche à droite et forment un seul panorama, comme sous Linux.
- Souris lue sur tout le bureau (crochet bas niveau) : clic sur un astre = zoom, molette,
  glisser = tourner, d'un écran à l'autre. Les clics passent toujours au bureau (icônes).
- Espace deux fois en suivant la Lune quantique (bureau au premier plan) = saut manuel.
- Écran recouvert par une fenêtre plein écran ou agrandie (jeu…) : on ne le dessine plus.
- Icône près de l'horloge : pause, son, démarrage avec Windows, journal, quitter.
- Écrans branchés/débranchés ou Explorer relancé : le programme se relance tout seul,
  sans revenir au début de la boucle.

Options :
  --fenetre [LxH]   fenêtre normale (essai, ou fond « Application » de Wallpaper Engine)
  --capture FICHIER.png [T]   dessine l'instant T (60 s par défaut) de chaque écran et quitte
Variables : les mêmes que sous Linux (OW_FPS, OW_TIME, OW_SS, OW_SIGNAL…), plus
OW_ASSETS (dossier des modèles ; défaut : « assets » à côté de l'exe, sinon ceux refaits depuis le jeu
de la personne au premier lancement, dans %LOCALAPPDATA%\\OuterWildsWallpaper\\assets : preparation_win.py).
"""
import ctypes, json, os, sys, time, traceback
from ctypes import wintypes as W

FROZEN = getattr(sys, "frozen", False)
BASE = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
DATA = os.path.join(os.environ.get("LOCALAPPDATA") or BASE, "OuterWildsWallpaper")
os.makedirs(DATA, exist_ok=True)
LOG = os.path.join(DATA, "journal.txt")
if FROZEN or sys.stdout is None:            # exe sans console : journal dans un fichier
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 2_000_000:
            os.replace(LOG, LOG + ".ancien")
    except OSError:
        pass
    sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
if os.path.isfile(os.path.join(BASE, "assets", "proxies.json")):      # version perso : assets livrés à côté
    os.environ.setdefault("OW_ASSETS", os.path.join(BASE, "assets"))
elif "OW_ASSETS" not in os.environ and os.path.isfile(os.path.join(BASE, "recette.json")):
    # version à partager : rien du jeu n'est livré, les assets sont refaits depuis la copie de la personne
    os.environ["OW_ASSETS"] = os.path.join(DATA, "assets")
    try:
        import preparation_win
        if not preparation_win.preparer(BASE, os.environ["OW_ASSETS"]):
            print("préparation abandonnée", flush=True); sys.exit(1)
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        ctypes.windll.user32.MessageBoxW(None, f"La préparation du fond Outer Wilds a échoué.\n\nDétails : {LOG}", "Outer Wilds", 0x10)
        sys.exit(1)
print(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} démarrage, assets : {os.environ.get('OW_ASSETS')}", flush=True)

ARGS = sys.argv[1:]
WINDOWED = "--fenetre" in ARGS
CAPTURE = ARGS[ARGS.index("--capture") + 1] if "--capture" in ARGS else None

FPS = min(120.0, max(1.0, float(os.environ.get("OW_FPS", "30") or 30)))
GAP = int(os.environ.get("OW_GAP", "0"))
START = float(os.environ["OW_START"]) if "OW_START" in os.environ else None
FORCE = os.environ.get("OW_TIME")
DEMO = float(os.environ.get("OW_DEMO") or 0) or None
APPEAR = 1.5
RESUMED = START is not None or FORCE is not None
SHOWN = None
sim = Renderer = CTL = SIGNAL = None

# ------------------------------------------------------------------ Win32 (ctypes)
u32 = ctypes.WinDLL("user32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32")
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
ogl = ctypes.WinDLL("opengl32")
sh32 = ctypes.WinDLL("shell32")
LRESULT = ctypes.c_ssize_t
LONG_PTR = ctypes.c_ssize_t
HANDLE = ctypes.c_void_p


def fn(dll, name, res, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = res, list(args)
    return f


WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
MONITORENUMPROC = ctypes.WINFUNCTYPE(W.BOOL, W.HMONITOR, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                ("hCursor", HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR), ("hIconSm", W.HICON)]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD),
                ("szDevice", W.WCHAR * 32)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", W.POINT), ("mouseData", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class PIXELFORMATDESCRIPTOR(ctypes.Structure):
    _fields_ = [("nSize", W.WORD), ("nVersion", W.WORD), ("dwFlags", W.DWORD), ("iPixelType", W.BYTE),
                ("cColorBits", W.BYTE), ("cRedBits", W.BYTE), ("cRedShift", W.BYTE), ("cGreenBits", W.BYTE),
                ("cGreenShift", W.BYTE), ("cBlueBits", W.BYTE), ("cBlueShift", W.BYTE), ("cAlphaBits", W.BYTE),
                ("cAlphaShift", W.BYTE), ("cAccumBits", W.BYTE), ("cAccumRedBits", W.BYTE),
                ("cAccumGreenBits", W.BYTE), ("cAccumBlueBits", W.BYTE), ("cAccumAlphaBits", W.BYTE),
                ("cDepthBits", W.BYTE), ("cStencilBits", W.BYTE), ("cAuxBuffers", W.BYTE),
                ("iLayerType", W.BYTE), ("bReserved", W.BYTE), ("dwLayerMask", W.DWORD),
                ("dwVisibleMask", W.DWORD), ("dwDamageMask", W.DWORD)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
                ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128),
                ("dwState", W.DWORD), ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256),
                ("uVersion", W.UINT), ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", W.HICON)]


RegisterClassExW = fn(u32, "RegisterClassExW", W.ATOM, ctypes.POINTER(WNDCLASSEXW))
CreateWindowExW = fn(u32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int,
                     ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
DefWindowProcW = fn(u32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
DestroyWindow = fn(u32, "DestroyWindow", W.BOOL, W.HWND)
FindWindowW = fn(u32, "FindWindowW", W.HWND, W.LPCWSTR, W.LPCWSTR)
FindWindowExW = fn(u32, "FindWindowExW", W.HWND, W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR)
SendMessageTimeoutW = fn(u32, "SendMessageTimeoutW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT,
                         W.UINT, ctypes.POINTER(ctypes.c_size_t))
SendMessageW = fn(u32, "SendMessageW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
EnumWindows = fn(u32, "EnumWindows", W.BOOL, WNDENUMPROC, W.LPARAM)
SetParent = fn(u32, "SetParent", W.HWND, W.HWND, W.HWND)
GetWindowLongPtrW = fn(u32, "GetWindowLongPtrW", LONG_PTR, W.HWND, ctypes.c_int)
SetWindowLongPtrW = fn(u32, "SetWindowLongPtrW", LONG_PTR, W.HWND, ctypes.c_int, LONG_PTR)
SetWindowPos = fn(u32, "SetWindowPos", W.BOOL, W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                  ctypes.c_int, W.UINT)
ShowWindow = fn(u32, "ShowWindow", W.BOOL, W.HWND, ctypes.c_int)
MapWindowPoints = fn(u32, "MapWindowPoints", ctypes.c_int, W.HWND, W.HWND, ctypes.POINTER(W.POINT), W.UINT)
GetDC = fn(u32, "GetDC", W.HDC, W.HWND)
EnumDisplayMonitors = fn(u32, "EnumDisplayMonitors", W.BOOL, W.HDC, ctypes.POINTER(W.RECT), MONITORENUMPROC, W.LPARAM)
GetMonitorInfoW = fn(u32, "GetMonitorInfoW", W.BOOL, W.HMONITOR, ctypes.POINTER(MONITORINFOEXW))
MonitorFromWindow = fn(u32, "MonitorFromWindow", W.HMONITOR, W.HWND, W.DWORD)
PeekMessageW = fn(u32, "PeekMessageW", W.BOOL, ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT)
TranslateMessage = fn(u32, "TranslateMessage", W.BOOL, ctypes.POINTER(W.MSG))
DispatchMessageW = fn(u32, "DispatchMessageW", LRESULT, ctypes.POINTER(W.MSG))
MsgWaitForMultipleObjects = fn(u32, "MsgWaitForMultipleObjects", W.DWORD, W.DWORD, W.LPVOID, W.BOOL, W.DWORD, W.DWORD)
SetWindowsHookExW = fn(u32, "SetWindowsHookExW", HANDLE, ctypes.c_int, HOOKPROC, W.HINSTANCE, W.DWORD)
CallNextHookEx = fn(u32, "CallNextHookEx", LRESULT, HANDLE, ctypes.c_int, W.WPARAM, W.LPARAM)
UnhookWindowsHookEx = fn(u32, "UnhookWindowsHookEx", W.BOOL, HANDLE)
WindowFromPoint = fn(u32, "WindowFromPoint", W.HWND, W.POINT)
GetClassNameW = fn(u32, "GetClassNameW", ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
GetAncestor = fn(u32, "GetAncestor", W.HWND, W.HWND, W.UINT)
GetForegroundWindow = fn(u32, "GetForegroundWindow", W.HWND)
SetForegroundWindow = fn(u32, "SetForegroundWindow", W.BOOL, W.HWND)
GetWindowRect = fn(u32, "GetWindowRect", W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
GetClientRect = fn(u32, "GetClientRect", W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
IsZoomed = fn(u32, "IsZoomed", W.BOOL, W.HWND)
IsWindowVisible = fn(u32, "IsWindowVisible", W.BOOL, W.HWND)
GetAsyncKeyState = fn(u32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
GetCursorPos = fn(u32, "GetCursorPos", W.BOOL, ctypes.POINTER(W.POINT))
RegisterWindowMessageW = fn(u32, "RegisterWindowMessageW", W.UINT, W.LPCWSTR)
LoadCursorW = fn(u32, "LoadCursorW", HANDLE, W.HINSTANCE, W.LPVOID)
LoadIconW = fn(u32, "LoadIconW", W.HICON, W.HINSTANCE, W.LPVOID)
LoadImageW = fn(u32, "LoadImageW", HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, ctypes.c_int, ctypes.c_int, W.UINT)
CreatePopupMenu = fn(u32, "CreatePopupMenu", W.HMENU)
AppendMenuW = fn(u32, "AppendMenuW", W.BOOL, W.HMENU, W.UINT, ctypes.c_size_t, W.LPCWSTR)
TrackPopupMenu = fn(u32, "TrackPopupMenu", W.BOOL, W.HMENU, W.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                    W.HWND, W.LPVOID)
DestroyMenu = fn(u32, "DestroyMenu", W.BOOL, W.HMENU)
SetLayeredWindowAttributes = fn(u32, "SetLayeredWindowAttributes", W.BOOL, W.HWND, W.DWORD, W.BYTE, W.DWORD)
AdjustWindowRectEx = fn(u32, "AdjustWindowRectEx", W.BOOL, ctypes.POINTER(W.RECT), W.DWORD, W.BOOL, W.DWORD)
Shell_NotifyIconW = fn(sh32, "Shell_NotifyIconW", W.BOOL, W.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
ShellExecuteW = fn(sh32, "ShellExecuteW", HANDLE, W.HWND, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, ctypes.c_int)
ChoosePixelFormat = fn(g32, "ChoosePixelFormat", ctypes.c_int, W.HDC, ctypes.POINTER(PIXELFORMATDESCRIPTOR))
SetPixelFormat = fn(g32, "SetPixelFormat", W.BOOL, W.HDC, ctypes.c_int, ctypes.POINTER(PIXELFORMATDESCRIPTOR))
SwapBuffers = fn(g32, "SwapBuffers", W.BOOL, W.HDC)
wglCreateContext = fn(ogl, "wglCreateContext", HANDLE, W.HDC)
wglMakeCurrent = fn(ogl, "wglMakeCurrent", W.BOOL, W.HDC, HANDLE)
wglGetProcAddress = fn(ogl, "wglGetProcAddress", ctypes.c_void_p, ctypes.c_char_p)
GetModuleHandleW = fn(k32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)
CreateMutexW = fn(k32, "CreateMutexW", HANDLE, W.LPVOID, W.BOOL, W.LPCWSTR)
CloseHandle = fn(k32, "CloseHandle", W.BOOL, HANDLE)

WS_POPUP, WS_CHILD, WS_VISIBLE = 0x80000000, 0x40000000, 0x10000000
WS_CLIPSIBLINGS, WS_CLIPCHILDREN, WS_OVERLAPPEDWINDOW = 0x04000000, 0x02000000, 0x00CF0000
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_LAYERED = 0x80, 0x08000000, 0x80000
GWL_STYLE, GWL_EXSTYLE = -16, -20
SWP_NOACTIVATE, SWP_SHOWWINDOW, SWP_NOMOVE, SWP_NOSIZE = 0x10, 0x40, 0x2, 0x1
WM_DESTROY, WM_CLOSE, WM_SIZE, WM_PAINT, WM_ERASEBKGND = 0x2, 0x10, 0x5, 0xF, 0x14
WM_DISPLAYCHANGE, WM_DPICHANGED, WM_APP = 0x7E, 0x2E0, 0x8000
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONUP, WM_MOUSEWHEEL = 0x200, 0x201, 0x202, 0x205, 0x20A
WM_TRAY = WM_APP + 1
PM_REMOVE, QS_ALLINPUT = 1, 0x04FF
LVM_GETHOTITEM = 0x103D
VK_SPACE = 0x20
GA_ROOT = 2
PFD_DRAW_TO_WINDOW, PFD_SUPPORT_OPENGL, PFD_DOUBLEBUFFER = 0x4, 0x20, 0x1
DESKTOP_CLASSES = {"SysListView32", "SHELLDLL_DefView", "WorkerW", "Progman"}
CLASS = "OuterWildsWallpaper"
HINST = GetModuleHandleW(None)

try:                                        # pixels physiques sur chaque écran (pas d'agrandissement flou)
    u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        pass
try:
    ctypes.WinDLL("winmm").timeBeginPeriod(1)   # attentes à la milliseconde près
except Exception:
    pass


def class_name(h):
    buf = ctypes.create_unicode_buffer(64)
    GetClassNameW(h, buf, 64)
    return buf.value


# ------------------------------------------------------------------ réglages (icône)
SETTINGS = os.path.join(DATA, "reglages.json")
CFG = {"son": True, "pause": False}
try:
    CFG.update(json.load(open(SETTINGS, encoding="utf-8")))
except Exception:
    pass


def save_cfg():
    try:
        json.dump(CFG, open(SETTINGS, "w", encoding="utf-8"))
    except OSError:
        pass


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart(set_to=None):
    """Démarrage avec Windows (clé Run de l'utilisateur). Sans argument : état actuel."""
    import winreg
    exe = f'"{sys.executable}"' if FROZEN else f'"{sys.executable}" "{os.path.abspath(__file__)}"'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        if set_to is True:
            winreg.SetValueEx(k, CLASS, 0, winreg.REG_SZ, exe)
        elif set_to is False:
            try:
                winreg.DeleteValue(k, CLASS)
            except FileNotFoundError:
                pass
        try:
            return winreg.QueryValueEx(k, CLASS)[0] == exe
        except FileNotFoundError:
            return False


# ------------------------------------------------------------------ temps (comme wallpaper.py)
def loop_time(now=None):
    t = (time.monotonic() if now is None else now) - START
    if DEMO:
        sim.set_loop(int(t // DEMO))
        return t % DEMO
    if FORCE is not None:
        t += float(FORCE)
    sim.set_loop(int(START) + int(t // sim.CYCLE))
    return t % sim.CYCLE


def appear():
    if RESUMED:
        return sim.smoothstep(0.0, APPEAR, time.monotonic() - SHOWN)
    return 1.0


# ------------------------------------------------------------------ bureau (WorkerW)
def desktop_host():
    """Fenêtre où glisser le fond, sous les icônes. Renvoie (parent, insérer_après, mode).
    Avant Windows 11 24H2 : la WorkerW créée derrière SHELLDLL_DefView (fenêtre sœur).
    Depuis 24H2 : la WorkerW est une enfant de Progman → on se met dans Progman, juste
    sous SHELLDLL_DefView (les icônes)."""
    progman = FindWindowW("Progman", None)
    res = ctypes.c_size_t()
    SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0, 1000, ctypes.byref(res))
    SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(res))
    found = []

    def enum(h, _):
        if FindWindowExW(h, None, "SHELLDLL_DefView", None):
            found.append(h)
        return True
    cb = WNDENUMPROC(enum)
    EnumWindows(cb, 0)
    for h in found:
        if h != progman:
            ww = FindWindowExW(None, h, "WorkerW", None)
            if ww:
                return ww, None, "WorkerW"
    defview = FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    if defview and FindWindowExW(progman, None, "WorkerW", None):
        return progman, defview, "Progman (24H2)"
    ww = FindWindowExW(progman, None, "WorkerW", None)
    if ww:
        return ww, None, "WorkerW (dans Progman)"
    return progman, defview, "Progman"


def monitors():
    out = []

    def cb(hmon, hdc, rc, _):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(mi)
        GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcMonitor
        out.append((r.left, r.top, r.right - r.left, r.bottom - r.top, mi.szDevice, hmon))
        return True
    proc = MONITORENUMPROC(cb)
    EnumDisplayMonitors(None, None, proc, 0)
    return sorted(out, key=lambda m: (m[0], m[1]))


# ------------------------------------------------------------------ fenêtres + OpenGL
_WNDPROC_REF = None
SCREENS = []
TRAY_HWND = None
RESTART_AT = None
TASKBAR_CREATED = RegisterWindowMessageW("TaskbarCreated")


def wndproc(h, msg, wp, lp):
    try:
        if msg == WM_ERASEBKGND:
            return 1
        if msg == WM_PAINT:
            u32.ValidateRect(h, None)
            return 0
        if msg in (WM_DISPLAYCHANGE, WM_DPICHANGED) or (msg == TASKBAR_CREATED and TASKBAR_CREATED):
            restart_later("écrans modifiés" if msg != TASKBAR_CREATED else "Explorer relancé")
        elif msg == WM_APP + 2 and os.environ.get("OW_TEST") and SHOWN is not None:
            test_marks()                          # pilote de test : positions actuelles des astres
            return 0
        elif msg == WM_TRAY:
            if (lp & 0xFFFF) in (WM_RBUTTONUP, WM_LBUTTONUP):
                tray_menu()
            return 0
        elif WINDOWED and SCREENS and h == SCREENS[0].hwnd:
            if msg == WM_SIZE and SHOWN is not None:
                restart_later("fenêtre redimensionnée")
            elif msg in (WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE, WM_MOUSEWHEEL):
                x, y = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
                if msg == WM_MOUSEWHEEL:              # coordonnées écran : on repasse dans la fenêtre
                    pt = W.POINT(x, y)
                    MapWindowPoints(None, h, ctypes.byref(pt), 1)
                    x, y = pt.x, pt.y
                sc = SCREENS[0]
                POINTER.event(msg, x + sc.left, y + sc.top, ctypes.c_short((wp >> 16) & 0xFFFF).value, inside=True)
                if msg == WM_LBUTTONDOWN:
                    u32.SetCapture(h)
                elif msg == WM_LBUTTONUP:
                    u32.ReleaseCapture()
                return 0
            elif msg == WM_CLOSE:
                quit_now()
                return 0
    except Exception:
        traceback.print_exc()
    return DefWindowProcW(h, msg, wp, lp)


def register_class():
    global _WNDPROC_REF
    _WNDPROC_REF = WNDPROC(wndproc)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(wc)
    wc.style = 0x20 | 0x2 | 0x1                 # CS_OWNDC | CS_HREDRAW | CS_VREDRAW
    wc.lpfnWndProc = _WNDPROC_REF
    wc.hInstance = HINST
    wc.hCursor = LoadCursorW(None, ctypes.c_void_p(32512))
    wc.hIcon = app_icon()
    wc.lpszClassName = CLASS
    if not RegisterClassExW(ctypes.byref(wc)):
        raise OSError(f"RegisterClassExW : {ctypes.get_last_error()}")


_ICON = None


def app_icon():
    global _ICON
    if _ICON is None:
        for p in (os.path.join(BASE, "outer-wilds.ico"), os.path.join(getattr(sys, "_MEIPASS", BASE), "outer-wilds.ico")):
            if os.path.exists(p):
                _ICON = LoadImageW(None, p, 1, 0, 0, 0x10 | 0x40)   # IMAGE_ICON, LR_LOADFROMFILE | LR_DEFAULTSIZE
                if _ICON:
                    break
        if not _ICON:
            _ICON = LoadIconW(None, ctypes.c_void_p(32512))
    return _ICON


_swap_interval = None


class Screen:
    def __init__(self, left, top, w, h, panel_x, total_w, name, hmon, host=None):
        self.left, self.top, self.w, self.h = left, top, w, h
        self.panel_x, self.total_w, self.name, self.hmon = panel_x, total_w, name, hmon
        self.renderer = None
        self.covered = False
        if host == "cachée":                      # --capture : fenêtre invisible, rendu hors écran
            self.hwnd = CreateWindowExW(WS_EX_TOOLWINDOW, CLASS, "Outer Wilds", WS_POPUP, left, top, w, h,
                                        None, None, HINST, None)
        elif host is None:                        # fenêtre normale (--fenetre)
            style = WS_OVERLAPPEDWINDOW | WS_VISIBLE | WS_CLIPSIBLINGS | WS_CLIPCHILDREN
            rc = W.RECT(0, 0, w, h)
            AdjustWindowRectEx(ctypes.byref(rc), style, False, 0)
            self.hwnd = CreateWindowExW(0, CLASS, "Outer Wilds", style, 80, 80, rc.right - rc.left,
                                        rc.bottom - rc.top, None, None, HINST, None)
            cr = W.RECT()
            GetClientRect(self.hwnd, ctypes.byref(cr))
            self.w, self.h = cr.right, cr.bottom
            pt = W.POINT(0, 0)
            MapWindowPoints(self.hwnd, None, ctypes.byref(pt), 1)
            self.left, self.top = pt.x, pt.y
        else:                                     # derrière les icônes
            parent, after, mode = host
            self.hwnd = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, CLASS, "Outer Wilds", WS_POPUP,
                                        left, top, w, h, None, None, HINST, None)
            if not self.hwnd:
                raise OSError(f"CreateWindowExW : {ctypes.get_last_error()}")
            SetWindowLongPtrW(self.hwnd, GWL_STYLE, WS_CHILD | WS_CLIPSIBLINGS | WS_CLIPCHILDREN)
            if mode.startswith("Progman") and os.environ.get("OW_LAYERED", "1") != "0":
                # 24H2 : Progman est composé par DWM sans surface « redirigée » ; une fenêtre
                # enfant « layered » opaque y est affichée (méthode de Lively)
                ex = GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
                SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
                SetLayeredWindowAttributes(self.hwnd, 0, 255, 0x2)
            SetParent(self.hwnd, parent)
            pt = W.POINT(left, top)               # écran -> coordonnées du parent
            MapWindowPoints(None, parent, ctypes.byref(pt), 1)
            SetWindowPos(self.hwnd, after, pt.x, pt.y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW | (0 if after else 0x4))
            ShowWindow(self.hwnd, 4)              # SW_SHOWNOACTIVATE
        self.dc = GetDC(self.hwnd)
        pfd = PIXELFORMATDESCRIPTOR()
        pfd.nSize, pfd.nVersion = ctypes.sizeof(pfd), 1
        pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER
        pfd.cColorBits, pfd.cAlphaBits, pfd.cDepthBits = 32, 8, 24
        fmt = ChoosePixelFormat(self.dc, ctypes.byref(pfd))
        if not fmt or not SetPixelFormat(self.dc, fmt, ctypes.byref(pfd)):
            raise OSError("format de pixel OpenGL refusé")
        self.glrc = wglCreateContext(self.dc)
        if not self.glrc:
            raise OSError("pas de contexte OpenGL (pilote graphique ?)")
        self.current()
        global _swap_interval
        p = wglGetProcAddress(b"wglSwapIntervalEXT")
        if p:                                     # pas d'attente du rafraîchissement par écran :
            ctypes.WINFUNCTYPE(W.BOOL, ctypes.c_int)(p)(0)   # on cadence nous-mêmes (N écrans)
        import moderngl
        self.ctx = moderngl.create_context(require=330)
        self.fb = self.ctx.detect_framebuffer(0)
        print(f"écran {name} : {w}×{h} à ({left}, {top}), panorama x={panel_x} / {total_w}, "
              f"OpenGL {self.ctx.info.get('GL_VERSION')} {self.ctx.info.get('GL_RENDERER')}", flush=True)
        self.black()

    def current(self):
        wglMakeCurrent(self.dc, self.glrc)

    def black(self):
        self.current()
        self.fb.use()
        self.fb.clear(0.0, 0.0, 0.0, 1.0)
        SwapBuffers(self.dc)

    def load(self):
        self.current()
        self.renderer = Renderer(self.ctx, self.w, self.h, self.panel_x, self.total_w)
        tex = self.ctx.texture((self.w, self.h), 4)
        fbo = self.ctx.framebuffer(color_attachments=[tex])
        self.renderer.render(0.0, fbo)
        self.ctx.finish()
        fbo.release(); tex.release()

    def draw(self, T):
        self.current()
        self.renderer.appear = appear()
        st = sim.State(T)
        self.renderer.render(T, self.fb, CTL.pose(st), st)
        SwapBuffers(self.dc)

    def contains(self, x, y):
        return self.left <= x < self.left + self.w and self.top <= y < self.top + self.h

    def pick(self, x, y):
        st = sim.State(loop_time())
        return self.renderer.pick(st, CTL.pose(st), self.panel_x + (x - self.left), self.h - (y - self.top), min_px=30.0)


def is_ours(h):
    return any(h == s.hwnd for s in SCREENS)


def desktop_under(x, y):
    """(sur le bureau ?, sur une icône ?) au point (x, y) de l'écran."""
    h = WindowFromPoint(W.POINT(x, y))
    if not h:
        return False, False
    if is_ours(h):
        return True, False
    cls = class_name(h)
    if cls not in DESKTOP_CLASSES:
        return False, False
    if class_name(GetAncestor(h, GA_ROOT)) not in ("Progman", "WorkerW"):
        return False, False
    icon = cls == "SysListView32" and SendMessageW(h, LVM_GETHOTITEM, 0, 0) != -1
    return True, icon


def desktop_focused():
    fg = GetForegroundWindow()
    return (not fg) or is_ours(fg) or class_name(fg) in ("Progman", "WorkerW", "Shell_TrayWnd")


def update_covered():
    """Écrans entièrement cachés par la fenêtre au premier plan (jeu, vidéo, fenêtre agrandie)."""
    fg = GetForegroundWindow()
    if WINDOWED or not fg or desktop_focused() or not IsWindowVisible(fg):
        for s in SCREENS:
            if s.covered:
                print(f"écran {s.name} : visible", flush=True)
            s.covered = False
        return
    r = W.RECT()
    GetWindowRect(fg, ctypes.byref(r))
    zoomed = bool(IsZoomed(fg))
    mon = MonitorFromWindow(fg, 0)
    for s in SCREENS:
        full = r.left <= s.left and r.top <= s.top and r.right >= s.left + s.w and r.bottom >= s.top + s.h
        cov = full or (zoomed and mon == s.hmon)
        if cov != s.covered:
            print(f"écran {s.name} : {'caché (plus dessiné)' if cov else 'visible'}", flush=True)
        s.covered = cov


# ------------------------------------------------------------------ souris et clavier
class Pointer:
    """Clic, glisser (même d'un écran à l'autre) et molette, en coordonnées écran."""
    def __init__(self):
        self.on = False
        self.moved = False
        self.x0 = self.y0 = self.x = self.y = 0
        self.pending = []                         # évènements du crochet, traités dans la boucle
        self.acc = 0                              # molette fine (souris haute résolution) : fractions de cran
        self.last_move = None

    def event(self, msg, x, y, delta=0, inside=False):
        if msg == WM_MOUSEMOVE:
            self.last_move = (x, y, inside)
        else:
            self.pending.append((msg, x, y, delta, inside))

    def process(self):
        evs, self.pending = self.pending, []
        for msg, x, y, delta, inside in evs:
            try:
                if msg == WM_LBUTTONDOWN:
                    self.down(x, y, inside)
                elif msg == WM_LBUTTONUP:
                    self.move(x, y)
                    self.up(x, y)
                elif msg == WM_MOUSEWHEEL:
                    self.wheel(x, y, delta, inside)
            except Exception:
                traceback.print_exc()
        if self.last_move is not None:
            x, y, _ = self.last_move
            self.last_move = None
            try:
                self.move(x, y)
            except Exception:
                traceback.print_exc()

    def screen_at(self, x, y):
        for s in SCREENS:
            if s.contains(x, y):
                return s
        return None

    def usable(self, x, y, inside):
        if SHOWN is None or CTL is None or CFG["pause"]:
            return False
        if inside:
            return True
        desk, icon = desktop_under(x, y)
        return desk and not icon

    def down(self, x, y, inside):
        if not self.usable(x, y, inside):
            return
        self.on, self.moved = True, False
        self.x0, self.y0, self.x, self.y = x, y, x, y
        CTL.stop_coast()

    def move(self, x, y):
        if not self.on:
            return
        if not self.moved and (x - self.x0) ** 2 + (y - self.y0) ** 2 < 36:
            return
        if not self.moved:
            print(f"glisser : début ({self.x0}, {self.y0}), cible {CTL.target()}", flush=True)
        self.moved = True
        dx, dy = x - self.x, y - self.y
        self.x, self.y = x, y
        if dx or dy:
            CTL.drag(dx, dy)

    def up(self, x, y):
        if not self.on:
            return
        self.on = False
        if self.moved:
            CTL.release()
            print(f"glisser : fin ({x}, {y})", flush=True)
            return
        s = self.screen_at(x, y)
        if s is None or s.renderer is None:
            return
        body = s.pick(x, y)
        CTL.click(body)
        print(f"clic : {body or 'vide'} -> cible {CTL.target()}", flush=True)

    def wheel(self, x, y, delta, inside):
        if not self.usable(x, y, inside) or delta == 0:
            return
        # Windows : +120 = un cran vers l'avant ; souris fines : morceaux plus petits, regroupés
        if (self.acc > 0) != (delta > 0):
            self.acc = 0
        self.acc += delta
        notches = int(self.acc / 120)
        if notches == 0:
            return
        self.acc -= notches * 120
        dy = float(-notches)                      # GTK : +1 = vers le bas (recule)
        print(f"molette : {dy:+.0f}, cible {CTL.target()}", flush=True)
        if CTL.target() is None:
            if dy < 0:
                s = self.screen_at(x, y)
                body = s.pick(x, y) if s and s.renderer else None
                if body:
                    CTL.click(body)
        else:
            CTL.wheel(dy)


POINTER = Pointer()
_HOOK = None
_HOOK_REF = None


def hook_proc(code, wp, lp):
    if code >= 0 and wp in (WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEWHEEL):
        try:
            m = ctypes.cast(lp, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            delta = ctypes.c_short((m.mouseData >> 16) & 0xFFFF).value if wp == WM_MOUSEWHEEL else 0
            POINTER.event(wp, m.pt.x, m.pt.y, delta)
        except Exception:
            pass
    return CallNextHookEx(_HOOK, code, wp, lp)    # on ne bloque jamais rien : le bureau reçoit tout


def install_hook():
    global _HOOK, _HOOK_REF
    _HOOK_REF = HOOKPROC(hook_proc)
    _HOOK = SetWindowsHookExW(14, _HOOK_REF, HINST, 0)   # WH_MOUSE_LL
    if not _HOOK:
        print(f"souris : crochet refusé ({ctypes.get_last_error()}), le fond ne sera pas cliquable", flush=True)


class DoubleTap:
    def __init__(self, gap=0.45):
        self.gap, self.down, self.last = gap, False, None

    def press(self, now):
        if self.down:
            return False
        self.down = True
        if self.last is not None and now - self.last < self.gap:
            self.last = None
            return True
        self.last = now
        return False

    def release(self):
        self.down = False


SPACE = DoubleTap()


def poll_keys():
    """Espace deux fois en suivant la Lune quantique, quand le bureau a le clavier."""
    if CTL is None or SHOWN is None or CTL.target() != "qm" or not desktop_focused():
        SPACE.release()
        return
    if GetAsyncKeyState(VK_SPACE) & 0x8000:
        if SPACE.press(time.monotonic()):
            T = loop_time()
            ok, why = sim.qm_manual_jump(T)
            print(f"saut manuel : {'oui' if ok else 'refusé (' + why + ')'} à T={T:.1f}", flush=True)
    else:
        SPACE.release()


# ------------------------------------------------------------------ icône près de l'horloge
_NID = None


def tray_add():
    global _NID
    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(nid)
    nid.hWnd, nid.uID = TRAY_HWND, 1
    nid.uFlags = 0x1 | 0x2 | 0x4                  # NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = WM_TRAY
    nid.hIcon = app_icon()
    nid.szTip = "Fond Outer Wilds"
    Shell_NotifyIconW(0, ctypes.byref(nid))       # NIM_ADD
    _NID = nid


def tray_remove():
    if _NID is not None:
        Shell_NotifyIconW(2, ctypes.byref(_NID))  # NIM_DELETE


def tray_menu():
    m = CreatePopupMenu()
    try:
        auto = autostart()
    except Exception:
        auto = None
    CHECK, GRAY = 0x8, 0x1
    AppendMenuW(m, CHECK if CFG["pause"] else 0, 1, "Pause")
    AppendMenuW(m, CHECK if CFG["son"] else 0, 2, "Son du Signalscope")
    AppendMenuW(m, (CHECK if auto else 0) | (GRAY if auto is None else 0), 3, "Démarrer avec Windows")
    AppendMenuW(m, 0x800, 0, None)                # séparateur
    AppendMenuW(m, 0, 4, "Revenir à la vue d'ensemble")
    AppendMenuW(m, 0, 5, "Ouvrir le journal")
    AppendMenuW(m, 0x800, 0, None)
    AppendMenuW(m, 0, 6, "Quitter")
    pt = W.POINT()
    GetCursorPos(ctypes.byref(pt))
    SetForegroundWindow(TRAY_HWND)
    cmd = TrackPopupMenu(m, 0x100 | 0x20, pt.x, pt.y, 0, TRAY_HWND, None)   # TPM_RETURNCMD | TPM_BOTTOMALIGN
    DestroyMenu(m)
    print(f"menu : choix {cmd}", flush=True)
    if cmd == 1:
        CFG["pause"] = not CFG["pause"]
        save_cfg()
        print(f"pause : {'oui' if CFG['pause'] else 'non'}", flush=True)
    elif cmd == 2:
        CFG["son"] = not CFG["son"]
        save_cfg()
        print(f"son : {'oui' if CFG['son'] else 'non'}", flush=True)
        apply_sound()
    elif cmd == 3 and auto is not None:
        print(f"démarrage avec Windows : {'oui' if autostart(not auto) else 'non'}", flush=True)
    elif cmd == 4 and CTL is not None:
        CTL.click(None)
    elif cmd == 5:
        ShellExecuteW(None, "open", LOG, None, None, 1)
    elif cmd == 6:
        quit_now()


def apply_sound():
    if SIGNAL is None:
        return
    if CFG["son"]:
        SIGNAL.ok, SIGNAL.target = True, object()   # la prochaine cible sera rejouée
    else:
        SIGNAL.stop()
        SIGNAL.ok = False


# ------------------------------------------------------------------ relance / sortie
MUTEX = None


def restart_later(why):
    global RESTART_AT
    if RESTART_AT is None:
        print(f"{why} : relance dans 2 s", flush=True)
    RESTART_AT = time.monotonic() + 2.0           # repoussé tant que ça bouge


def restart_now():
    import subprocess
    if START is not None:
        os.environ["OW_START"] = repr(START)
    if sim is not None:
        os.environ["OW_QM_JUMPS"] = sim.qm_manual_dump()
    cleanup()
    args = [sys.executable] + (ARGS if FROZEN else [os.path.abspath(__file__)] + ARGS)
    subprocess.Popen(args, env=os.environ, close_fds=True)
    os._exit(0)


def cleanup():
    if SIGNAL is not None:
        try:
            SIGNAL.stop()
        except Exception:
            pass
    tray_remove()
    if _HOOK:
        UnhookWindowsHookEx(_HOOK)
    for s in SCREENS:
        DestroyWindow(s.hwnd)
    if MUTEX:
        CloseHandle(MUTEX)


def quit_now():
    print("quitter", flush=True)
    cleanup()
    os._exit(0)


# ------------------------------------------------------------------ démarrage et boucle
def build_screens():
    mons = monitors()
    if not mons:
        raise OSError("aucun écran trouvé")
    if WINDOWED:
        size = next((a for a in ARGS if "x" in a and a.replace("x", "").isdigit()), None)
        w, h = (int(v) for v in size.split("x")) if size else (1600, 450)
        SCREENS.append(Screen(0, 0, w, h, 0, w, "fenêtre", None))
        SCREENS[0].total_w = SCREENS[0].w
        return
    host = "cachée" if CAPTURE else desktop_host()
    print(f"bureau : {host if CAPTURE else host[2]}", flush=True)
    total = sum(m[2] for m in mons) + GAP * (len(mons) - 1)
    x = 0
    for left, top, w, h, name, hmon in mons:
        SCREENS.append(Screen(left, top, w, h, x, total, name, hmon, host))
        x += w + GAP


def load_engine():
    global sim, Renderer, CTL, SIGNAL
    import sim as _sim, camera
    from render import Renderer as _R
    sim, Renderer = _sim, _R
    CTL = camera.Controller()
    try:
        import signalscope
        SIGNAL = signalscope.Signalscope()
        apply_sound()
    except Exception as e:
        print(f"signalscope : indisponible ({e})", flush=True)
    t0 = time.monotonic()
    for s in SCREENS:
        s.load()
        pump()                                    # Windows ne doit pas croire le programme figé
    import render, gc
    render.forget_pixels()
    gc.collect()
    CTL.radius = SCREENS[0].renderer.core_rad
    print(f"moteurs prêts en {time.monotonic() - t0:.1f} s", flush=True)


def pump():
    msg = W.MSG()
    while PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
        TranslateMessage(ctypes.byref(msg))
        DispatchMessageW(ctypes.byref(msg))


def capture(path, T):
    """Rendu hors écran de l'instant T, panorama complet (tous les écrans côte à côte)."""
    from PIL import Image
    st = sim.State(T)
    import camera
    parts = []
    for s in SCREENS:
        s.current()
        tex = s.ctx.texture((s.w, s.h), 4)
        fbo = s.ctx.framebuffer(color_attachments=[tex])
        s.renderer.render(T, fbo, CTL.pose(st), st)
        img = Image.frombytes("RGBA", (s.w, s.h), fbo.read(components=4)).transpose(Image.FLIP_TOP_BOTTOM)
        parts.append(img)
        fbo.release(); tex.release()
    out = Image.new("RGB", (sum(p.width for p in parts), max(p.height for p in parts)))
    x = 0
    for p in parts:
        out.paste(p.convert("RGB"), (x, 0))
        x += p.width
    out.save(path)
    print(f"capture : {path} ({out.width}×{out.height}, T={T})", flush=True)


def test_marks():
    """OW_TEST=1 : note un point de l'écran sur chaque astre visible (pour le pilote de test)."""
    seen = {}
    for s in SCREENS:
        for y in range(s.top + 10, s.top + s.h, 12):
            for x in range(s.left + 10, s.left + s.w, 12):
                b = s.pick(x, y)
                if b and b not in seen:
                    seen[b] = (x, y)
    for b, (x, y) in seen.items():
        print(f"repère : {b} {x} {y}", flush=True)
    print("repères : fin", flush=True)


FRAMES = 0


def main():
    global MUTEX, TRAY_HWND, START, SHOWN, RESTART_AT
    if not CAPTURE:
        MUTEX = CreateMutexW(None, False, "Local\\OuterWildsWallpaper")
        if ctypes.get_last_error() == 183 and not os.environ.get("OW_START"):   # ERROR_ALREADY_EXISTS
            print("déjà lancé : on s'arrête", flush=True)
            return
    register_class()
    # fenêtre cachée : messages de l'icône, changements d'écran, Explorer relancé
    TRAY_HWND = CreateWindowExW(WS_EX_TOOLWINDOW, CLASS, "Outer Wilds (messages)", WS_POPUP, 0, 0, 0, 0,
                                None, None, HINST, None)
    build_screens()
    pump()
    load_engine()
    if CAPTURE:
        T = float(ARGS[ARGS.index("--capture") + 2]) if len(ARGS) > ARGS.index("--capture") + 2 else 60.0
        START = time.monotonic()
        capture(CAPTURE, T)
        cleanup()
        return
    if START is None:
        START = time.monotonic()
    loop_time()
    if os.environ.get("OW_QM_JUMPS"):
        sim.qm_manual_load(os.environ["OW_QM_JUMPS"])
    SHOWN = time.monotonic()
    tray_add()
    if not WINDOWED:
        install_hook()
    print(f"départ (T={loop_time():.1f})", flush=True)
    if os.environ.get("OW_TEST"):
        test_marks()
    period = 1.0 / FPS
    next_frame = time.monotonic()
    last_cover = 0.0
    while True:
        pump()
        POINTER.process()
        now = time.monotonic()
        if RESTART_AT is not None and now >= RESTART_AT:
            restart_now()
        if now >= next_frame:
            next_frame = max(next_frame + period, now + period - 0.004)
            poll_keys()
            if now - last_cover > 0.5:
                update_covered()
                last_cover = now
            if SIGNAL is not None:
                try:
                    SIGNAL.set_target(CTL.target())
                    if CTL.target() == "sun":
                        import math, camera
                        zk = CTL.man.get("sun", {}).get("zg", 1.0)
                        SIGNAL.sun_zoom(math.floor(math.log(max(zk, 1e-6)) / math.log(camera.ZK_STEP) + 0.01))
                except Exception as e:
                    print(f"signalscope : erreur ({e})", flush=True)
            if not CFG["pause"]:
                T = loop_time()
                global FRAMES
                for s in SCREENS:
                    if not s.covered:
                        s.draw(T)
                FRAMES += 1
                if FRAMES % 300 == 0:
                    print(f"images : {FRAMES}, T={T:.1f}, cachés {sum(s.covered for s in SCREENS)}", flush=True)
        wait = max(0.0, next_frame - time.monotonic())
        MsgWaitForMultipleObjects(0, None, False, int(wait * 1000), QS_ALLINPUT)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        try:
            if not CAPTURE:
                u32.MessageBoxW(None, f"Le fond Outer Wilds s'est arrêté.\n\nDétails : {LOG}", "Outer Wilds", 0x10)
        except Exception:
            pass
        cleanup()
        sys.exit(1)
