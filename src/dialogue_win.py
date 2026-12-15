"""Fenêtre d'installation / de réglages : toutes les questions sur un seul écran, comme un installeur.

    choix = fenetre(titre_bouton="Installer", sous_titre=None, demarrage=True,
                    ecrans=[Ecran(cle, nom, detail, (left, top, w, h), actif)], autres=["Wallpaper Engine"])
    -> None si annulé, sinon {"demarrage": bool, "ecrans": {cle: bool}, "autres": bool}

- en-tête sombre (le ciel d'Outer Wilds), bouton principal orange ;
- les écrans dessinés à leur place, comme dans les paramètres d'affichage de Windows :
  clic (ou touche 1, 2, 3…) = fond activé / désactivé sur cet écran ;
- une section n'apparaît que si elle sert (paramètre None ou liste vide = absente).
Win32 pur (ctypes) : net en 125 / 150 % (DPI), clavier (Tab, Entrée, Échap, chiffres).
"""
import ctypes, os, sys
from collections import namedtuple
from ctypes import wintypes as W

Ecran = namedtuple("Ecran", "cle nom detail rect actif")

u32 = ctypes.WinDLL("user32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32")
k32 = ctypes.WinDLL("kernel32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


def _fn(dll, name, res, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = res, list(args)
    return f


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON), ("hCursor", W.HANDLE),
                ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR), ("hIconSm", W.HICON)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", W.HDC), ("fErase", W.BOOL), ("rcPaint", W.RECT), ("fRestore", W.BOOL),
                ("fIncUpdate", W.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


class DRAWITEMSTRUCT(ctypes.Structure):
    _fields_ = [("CtlType", W.UINT), ("CtlID", W.UINT), ("itemID", W.UINT), ("itemAction", W.UINT),
                ("itemState", W.UINT), ("hwndItem", W.HWND), ("hDC", W.HDC), ("rcItem", W.RECT), ("itemData", ctypes.c_size_t)]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("dwFlags", W.DWORD), ("hwndTrack", W.HWND), ("dwHoverTime", W.DWORD)]


RegisterClassExW = _fn(u32, "RegisterClassExW", W.ATOM, ctypes.POINTER(WNDCLASSEXW))
CreateWindowExW = _fn(u32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
DefWindowProcW = _fn(u32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
SendMessageW = _fn(u32, "SendMessageW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
GetMessageW = _fn(u32, "GetMessageW", W.BOOL, ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
IsDialogMessageW = _fn(u32, "IsDialogMessageW", W.BOOL, W.HWND, ctypes.POINTER(W.MSG))
TranslateMessage = _fn(u32, "TranslateMessage", W.BOOL, ctypes.POINTER(W.MSG))
DispatchMessageW = _fn(u32, "DispatchMessageW", LRESULT, ctypes.POINTER(W.MSG))
DestroyWindow = _fn(u32, "DestroyWindow", W.BOOL, W.HWND)
ShowWindow = _fn(u32, "ShowWindow", W.BOOL, W.HWND, ctypes.c_int)
SetForegroundWindow = _fn(u32, "SetForegroundWindow", W.BOOL, W.HWND)
SetFocus = _fn(u32, "SetFocus", W.HWND, W.HWND)
AdjustWindowRectEx = _fn(u32, "AdjustWindowRectEx", W.BOOL, ctypes.POINTER(W.RECT), W.DWORD, W.BOOL, W.DWORD)
GetClientRect = _fn(u32, "GetClientRect", W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
InvalidateRect = _fn(u32, "InvalidateRect", W.BOOL, W.HWND, ctypes.c_void_p, W.BOOL)
BeginPaint = _fn(u32, "BeginPaint", W.HDC, W.HWND, ctypes.POINTER(PAINTSTRUCT))
EndPaint = _fn(u32, "EndPaint", W.BOOL, W.HWND, ctypes.POINTER(PAINTSTRUCT))
FillRect = _fn(u32, "FillRect", ctypes.c_int, W.HDC, ctypes.POINTER(W.RECT), W.HBRUSH)
DrawTextW = _fn(u32, "DrawTextW", ctypes.c_int, W.HDC, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.RECT), W.UINT)
DrawIconEx = _fn(u32, "DrawIconEx", W.BOOL, W.HDC, ctypes.c_int, ctypes.c_int, W.HICON, ctypes.c_int, ctypes.c_int,
                 W.UINT, W.HBRUSH, W.UINT)
LoadImageW = _fn(u32, "LoadImageW", W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, ctypes.c_int, ctypes.c_int, W.UINT)
LoadCursorW = _fn(u32, "LoadCursorW", W.HANDLE, W.HINSTANCE, W.LPVOID)
SetCursor = _fn(u32, "SetCursor", W.HANDLE, W.HANDLE)
GetSystemMetrics = _fn(u32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
TrackMouseEvent = _fn(u32, "TrackMouseEvent", W.BOOL, ctypes.POINTER(TRACKMOUSEEVENT))
CreateFontW = _fn(g32, "CreateFontW", W.HFONT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                  W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR)
CreateSolidBrush = _fn(g32, "CreateSolidBrush", W.HBRUSH, W.COLORREF)
CreatePen = _fn(g32, "CreatePen", W.HPEN, ctypes.c_int, ctypes.c_int, W.COLORREF)
SelectObject = _fn(g32, "SelectObject", W.HGDIOBJ, W.HDC, W.HGDIOBJ)
RoundRect = _fn(g32, "RoundRect", W.BOOL, W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
SetTextColor = _fn(g32, "SetTextColor", W.COLORREF, W.HDC, W.COLORREF)
SetBkColor = _fn(g32, "SetBkColor", W.COLORREF, W.HDC, W.COLORREF)
SetBkMode = _fn(g32, "SetBkMode", ctypes.c_int, W.HDC, ctypes.c_int)
CreateCompatibleDC = _fn(g32, "CreateCompatibleDC", W.HDC, W.HDC)
CreateCompatibleBitmap = _fn(g32, "CreateCompatibleBitmap", W.HBITMAP, W.HDC, ctypes.c_int, ctypes.c_int)
BitBlt = _fn(g32, "BitBlt", W.BOOL, W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HDC, ctypes.c_int,
             ctypes.c_int, W.DWORD)
DeleteDC = _fn(g32, "DeleteDC", W.BOOL, W.HDC)
DeleteObject = _fn(g32, "DeleteObject", W.BOOL, W.HANDLE)
GetStockObject = _fn(g32, "GetStockObject", W.HGDIOBJ, ctypes.c_int)
GetModuleHandleW = _fn(k32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)

WS_OVERLAPPED, WS_CAPTION, WS_SYSMENU, WS_VISIBLE, WS_CHILD, WS_TABSTOP = 0x0, 0xC00000, 0x80000, 0x10000000, 0x40000000, 0x10000
BS_AUTOCHECKBOX, BS_PUSHBUTTON, BS_OWNERDRAW = 0x3, 0x0, 0xB
SS_NOPREFIX = 0x80
WM_DESTROY, WM_CLOSE, WM_COMMAND, WM_PAINT, WM_SETFONT, WM_ERASEBKGND = 0x2, 0x10, 0x111, 0xF, 0x30, 0x14
WM_CTLCOLORSTATIC, WM_CTLCOLORBTN, WM_DRAWITEM, WM_SETCURSOR = 0x138, 0x135, 0x2B, 0x20
WM_LBUTTONDOWN, WM_MOUSEMOVE, WM_MOUSELEAVE, WM_KEYDOWN, WM_CHAR, WM_GETDLGCODE = 0x201, 0x200, 0x2A3, 0x100, 0x102, 0x87
WM_SETFOCUS, WM_KILLFOCUS = 0x7, 0x8
BM_GETCHECK, BM_SETCHECK = 0xF0, 0xF1
IDOK, IDCANCEL = 1, 2
DT_CENTER, DT_VCENTER, DT_SINGLELINE, DT_END_ELLIPSIS, DT_NOPREFIX = 0x1, 0x4, 0x20, 0x8000, 0x800
ODS_SELECTED, ODS_FOCUS = 0x1, 0x10


def rgb(r, g, b):
    return r | (g << 8) | (b << 16)


# couleurs : le ciel d'Outer Wilds (bleu nuit) et l'orange de la flamme / du Soleil
NUIT, NUIT_TEXTE2 = rgb(16, 22, 38), rgb(168, 178, 200)
ORANGE, ORANGE_FONCE, ORANGE_CLAIR = rgb(232, 119, 46), rgb(200, 96, 30), rgb(253, 236, 224)
BLANC, TEXTE, TEXTE2, BANDE, BORD = rgb(255, 255, 255), rgb(31, 31, 31), rgb(107, 107, 107), rgb(243, 243, 243), rgb(229, 229, 229)
ECRAN_OFF, ECRAN_OFF_BORD = rgb(236, 238, 242), rgb(190, 194, 202)
CLASSE, CLASSE_ECRANS = "OuterWildsReglages", "OuterWildsEcrans"

_E = {}                           # état de la fenêtre ouverte


def _dpi():
    try:
        u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))     # net en 125 / 150 %
    except Exception:
        pass
    try:
        return u32.GetDpiForSystem() or 96
    except Exception:
        return 96


def _icone(taille):
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    for p in (os.path.join(base, "outer-wilds.ico"), os.path.join(getattr(sys, "_MEIPASS", base), "outer-wilds.ico"),
              os.path.join(os.path.dirname(base), "packaging", "outer-wilds.ico")):        # depuis les sources
        if os.path.exists(p):
            h = LoadImageW(None, p, 1, taille, taille, 0x10)          # IMAGE_ICON, LR_LOADFROMFILE
            if h:
                return h
    return None


def _texte(dc, txt, rc, police, couleur, fl=0):
    SelectObject(dc, police)
    SetTextColor(dc, couleur)
    SetBkMode(dc, 1)                                                  # TRANSPARENT
    DrawTextW(dc, txt, -1, ctypes.byref(rc), fl | DT_NOPREFIX)


def _rect_plein(dc, x0, y0, x1, y1, fond, bord, rayon, epaisseur=1):
    b = CreateSolidBrush(fond)
    p = CreatePen(0, epaisseur, bord)
    ob, op = SelectObject(dc, b), SelectObject(dc, p)
    RoundRect(dc, x0, y0, x1, y1, rayon, rayon)
    SelectObject(dc, ob); SelectObject(dc, op)
    DeleteObject(b); DeleteObject(p)


# ------------------------------------------------------------------ schéma des écrans
def _disposition(w, h):
    """Rectangles des écrans dans le schéma (w × h), proportions et positions réelles, centrés."""
    ecr = _E["ecrans"]
    s = _E["s"]
    x0 = min(e.rect[0] for e in ecr); y0 = min(e.rect[1] for e in ecr)
    x1 = max(e.rect[0] + e.rect[2] for e in ecr); y1 = max(e.rect[1] + e.rect[3] for e in ecr)
    marge = s(10)
    k = min((w - 2 * marge) / max(1, x1 - x0), (h - 2 * marge) / max(1, y1 - y0))
    ox = (w - (x1 - x0) * k) / 2; oy = (h - (y1 - y0) * k) / 2
    ecart = s(3)
    return [(int(ox + (e.rect[0] - x0) * k) + ecart, int(oy + (e.rect[1] - y0) * k) + ecart,
             int(ox + (e.rect[0] + e.rect[2] - x0) * k) - ecart, int(oy + (e.rect[1] + e.rect[3] - y0) * k) - ecart)
            for e in ecr]


def _dessine_ecrans(h, dc):
    rc = W.RECT()
    GetClientRect(h, ctypes.byref(rc))
    w, hh = rc.right, rc.bottom
    mem = CreateCompatibleDC(dc)
    bmp = CreateCompatibleBitmap(dc, w, hh)
    old = SelectObject(mem, bmp)
    fond = CreateSolidBrush(BLANC)
    FillRect(mem, ctypes.byref(rc), fond)
    DeleteObject(fond)
    s = _E["s"]
    _E["boites"] = _disposition(w, hh)
    for i, ((x0, y0, x1, y1), e) in enumerate(zip(_E["boites"], _E["ecrans"])):
        actif = _E["actifs"][e.cle]
        survol = _E.get("survol") == i
        focus = _E.get("focus_ecrans") and _E.get("curseur", 0) == i
        if actif:
            _rect_plein(mem, x0, y0, x1, y1, ORANGE_FONCE if survol else ORANGE, ORANGE_FONCE, s(10), s(2))
            c1, c2 = BLANC, rgb(255, 228, 208)
        else:
            _rect_plein(mem, x0, y0, x1, y1, rgb(226, 229, 235) if survol else ECRAN_OFF, ECRAN_OFF_BORD, s(10), s(2) if survol else s(1))
            c1, c2 = rgb(120, 126, 138), rgb(150, 156, 168)
        if focus:
            _rect_plein(mem, x0 - s(4), y0 - s(4), x1 + s(4), y1 + s(4), BLANC, rgb(60, 60, 60), s(14), 1)
            _rect_plein(mem, x0, y0, x1, y1, ORANGE if actif else ECRAN_OFF, ORANGE_FONCE if actif else ECRAN_OFF_BORD, s(10), s(2))
        bh = y1 - y0
        detail = e.detail if actif else "Pas de fond"
        fl = DT_CENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_VCENTER
        if bh >= s(86):          # grand : numéro, puis nom et définition
            top = y0 + (bh - s(76)) // 2
            _texte(mem, str(i + 1), W.RECT(x0, top, x1, top + s(38)), _E["p_num"], c1, fl)
            _texte(mem, e.nom, W.RECT(x0 + s(6), top + s(38), x1 - s(6), top + s(57)), _E["p_gras"], c1, fl)
            _texte(mem, detail, W.RECT(x0 + s(6), top + s(57), x1 - s(6), top + s(76)), _E["p"], c2, fl)
        else:                    # petit écran dans le schéma : « 3 · Nom » puis la définition
            top = y0 + (bh - s(40)) // 2
            _texte(mem, f"{i + 1}  ·  {e.nom}", W.RECT(x0 + s(6), top, x1 - s(6), top + s(20)), _E["p_gras"], c1, fl)
            _texte(mem, detail, W.RECT(x0 + s(6), top + s(20), x1 - s(6), top + s(40)), _E["p"], c2, fl)
    BitBlt(dc, 0, 0, w, hh, mem, 0, 0, 0x00CC0020)                   # SRCCOPY
    SelectObject(mem, old); DeleteObject(bmp); DeleteDC(mem)


def _basculer(i):
    e = _E["ecrans"][i]
    act = _E["actifs"]
    if act[e.cle] and sum(act.values()) <= 1:
        u32.MessageBeep(0x40)          # au moins un écran
        return
    act[e.cle] = not act[e.cle]
    InvalidateRect(_E["hecrans"], None, False)
    _maj_legende()


def _maj_legende():
    n = sum(_E["actifs"].values())
    t = len(_E["ecrans"])
    txt = ("Fond sur tous les écrans." if n == t else f"Fond sur {n} écran{'s' if n > 1 else ''} sur {t}.") + \
          "  Cliquez sur un écran pour l'activer ou le désactiver."
    u32.SetWindowTextW(_E["hlegende"], txt)


def _proc_ecrans(h, msg, wp, lp):
    if msg == WM_PAINT:
        ps = PAINTSTRUCT()
        dc = BeginPaint(h, ctypes.byref(ps))
        _dessine_ecrans(h, dc)
        EndPaint(h, ctypes.byref(ps))
        return 0
    if msg == WM_ERASEBKGND:
        return 1
    if msg in (WM_LBUTTONDOWN, WM_MOUSEMOVE):
        x, y = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
        hit = next((i for i, (x0, y0, x1, y1) in enumerate(_E.get("boites", [])) if x0 <= x < x1 and y0 <= y < y1), None)
        if msg == WM_LBUTTONDOWN:
            SetFocus(h)
            if hit is not None:
                _E["curseur"] = hit
                _basculer(hit)
            return 0
        if hit != _E.get("survol"):
            _E["survol"] = hit
            InvalidateRect(h, None, False)
            tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), 0x2, h, 0)    # TME_LEAVE
            TrackMouseEvent(ctypes.byref(tme))
        return 0
    if msg == WM_MOUSELEAVE:
        _E["survol"] = None
        InvalidateRect(h, None, False)
        return 0
    if msg == WM_SETCURSOR:
        if _E.get("survol") is not None:
            SetCursor(LoadCursorW(None, ctypes.c_void_p(32649)))              # main
            return 1
    if msg == WM_GETDLGCODE:
        return 0x1 | 0x4                     # flèches et caractères pour nous (Tab reste à la fenêtre)
    if msg in (WM_SETFOCUS, WM_KILLFOCUS):
        _E["focus_ecrans"] = msg == WM_SETFOCUS
        InvalidateRect(h, None, False)
        return 0
    if msg == WM_KEYDOWN:
        n = len(_E["ecrans"])
        if wp in (0x25, 0x26):               # gauche / haut
            _E["curseur"] = (_E.get("curseur", 0) - 1) % n; InvalidateRect(h, None, False); return 0
        if wp in (0x27, 0x28):               # droite / bas
            _E["curseur"] = (_E.get("curseur", 0) + 1) % n; InvalidateRect(h, None, False); return 0
        if wp == 0x20:                       # espace
            _basculer(_E.get("curseur", 0)); return 0
    if msg == WM_CHAR and 0x31 <= wp <= 0x39:
        i = wp - 0x31
        if i < len(_E["ecrans"]):
            _E["curseur"] = i
            _basculer(i)
        return 0
    return DefWindowProcW(h, msg, wp, lp)


# ------------------------------------------------------------------ fenêtre
def _proc(h, msg, wp, lp):
    e = _E
    if msg == WM_CTLCOLORSTATIC or msg == WM_CTLCOLORBTN:
        dans_entete = lp in e.get("entete", ())
        SetBkColor(wp, NUIT if dans_entete else BLANC)
        couleur = (BLANC if lp == e.get("htitre") else NUIT_TEXTE2) if dans_entete else \
            (TEXTE2 if lp in e.get("gris", ()) else TEXTE)
        SetTextColor(wp, couleur)
        return e["b_nuit"] if dans_entete else e["b_blanc"]
    if msg == WM_ERASEBKGND:
        return 1
    if msg == WM_PAINT:
        ps = PAINTSTRUCT()
        dc = BeginPaint(h, ctypes.byref(ps))
        rc = W.RECT()
        GetClientRect(h, ctypes.byref(rc))
        s = e["s"]
        haut_bande = rc.bottom - e["bande"]
        FillRect(dc, ctypes.byref(W.RECT(0, 0, rc.right, e["entete_h"])), e["b_nuit"])
        FillRect(dc, ctypes.byref(W.RECT(0, e["entete_h"] - s(3), rc.right, e["entete_h"])), e["b_orange"])
        FillRect(dc, ctypes.byref(W.RECT(0, e["entete_h"], rc.right, haut_bande)), e["b_blanc"])
        FillRect(dc, ctypes.byref(W.RECT(0, haut_bande, rc.right, haut_bande + max(1, s(1)))), e["b_bord"])
        FillRect(dc, ctypes.byref(W.RECT(0, haut_bande + max(1, s(1)), rc.right, rc.bottom)), e["b_bande"])
        if e.get("icone"):
            DrawIconEx(dc, e["L"], (e["entete_h"] - s(48)) // 2, e["icone"], s(48), s(48), 0, None, 0x3)
        EndPaint(h, ctypes.byref(ps))
        return 0
    if msg == WM_DRAWITEM:                    # bouton principal orange
        d = ctypes.cast(lp, ctypes.POINTER(DRAWITEMSTRUCT)).contents
        s = e["s"]
        r = d.rcItem
        fond = ORANGE_FONCE if d.itemState & ODS_SELECTED else ORANGE
        bb = CreateSolidBrush(BANDE)
        FillRect(d.hDC, ctypes.byref(r), bb); DeleteObject(bb)
        _rect_plein(d.hDC, r.left, r.top, r.right, r.bottom, fond, fond, s(8))
        _texte(d.hDC, e["titre_bouton"], W.RECT(r.left, r.top, r.right, r.bottom), e["p_gras"], BLANC,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE)
        if d.itemState & ODS_FOCUS:
            _rect_plein(d.hDC, r.left + s(3), r.top + s(3), r.right - s(3), r.bottom - s(3), fond, BLANC, s(6))
            _texte(d.hDC, e["titre_bouton"], W.RECT(r.left, r.top, r.right, r.bottom), e["p_gras"], BLANC,
                   DT_CENTER | DT_VCENTER | DT_SINGLELINE)
        return 1
    if msg == WM_COMMAND:
        cid = wp & 0xFFFF
        if cid in (IDOK, IDCANCEL):
            e["resultat"] = cid == IDOK
            e["lu"] = {k: SendMessageW(c, BM_GETCHECK, 0, 0) == 1 for k, c in e["cases"].items()}
            DestroyWindow(h)
            return 0
    if msg == WM_CLOSE:
        e["resultat"] = False
        DestroyWindow(h)
        return 0
    if msg == WM_DESTROY:
        e["fini"] = True
        return 0
    return DefWindowProcW(h, msg, wp, lp)


_PROC = WNDPROC(_proc)
_PROC_ECRANS = WNDPROC(_proc_ecrans)
_classes = False


def _enregistrer(hinst):
    global _classes
    if _classes:
        return
    for nom, proc, curseur in ((CLASSE, _PROC, 32512), (CLASSE_ECRANS, _PROC_ECRANS, 32512)):
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(wc)
        wc.style = 0x3                         # CS_HREDRAW | CS_VREDRAW
        wc.lpfnWndProc = proc
        wc.hInstance = hinst
        wc.hCursor = LoadCursorW(None, ctypes.c_void_p(curseur))
        wc.hIcon = (_icone(32) or 0) if nom == CLASSE else 0
        wc.lpszClassName = nom
        RegisterClassExW(ctypes.byref(wc))
    _classes = True


def fenetre(titre_bouton="Installer", sous_titre=None, demarrage=None, ecrans=None, autres=None):
    try:
        ctypes.WinDLL("comctl32").InitCommonControls()
    except Exception:
        pass
    dpi = _dpi()
    s = lambda v: int(round(v * dpi / 96))
    hinst = GetModuleHandleW(None)
    _enregistrer(hinst)
    police = lambda taille, poids, nom="Segoe UI": CreateFontW(-s(taille), 0, 0, 0, poids, 0, 0, 0, 1, 0, 0, 5, 0, nom)
    _E.clear()
    _E.update(s=s, fini=False, resultat=False, gris=set(), entete=set(), cases={}, titre_bouton=titre_bouton,
              p=police(12, 400), p_gras=police(12, 600, "Segoe UI Semibold"), p_titre=police(22, 600, "Segoe UI Semibold"),
              p_section=police(14, 600, "Segoe UI Semibold"), p_num=police(30, 300, "Segoe UI Light"),
              b_nuit=CreateSolidBrush(NUIT), b_orange=CreateSolidBrush(ORANGE), b_blanc=CreateSolidBrush(BLANC),
              b_bord=CreateSolidBrush(BORD), b_bande=CreateSolidBrush(BANDE),
              ecrans=list(ecrans or []), actifs={e.cle: bool(e.actif) for e in (ecrans or [])},
              icone=_icone(s(48)), bande=s(64), entete_h=s(96), L=s(28))
    L, LARG = _E["L"], s(560)
    plan = []                     # (classe, texte, style, x, y, w, h, police, rôle, clé)
    # en-tête
    plan.append(("STATIC", "Fond d'écran Outer Wilds", SS_NOPREFIX, L + s(62), s(22), LARG - L - s(90), s(32),
                 _E["p_titre"], "titre", None))
    plan.append(("STATIC", sous_titre or "Le système solaire d'Outer Wilds, en direct derrière vos icônes.",
                 SS_NOPREFIX, L + s(62), s(56), LARG - L - s(90), s(20), _E["p"], "entete", None))
    y = _E["entete_h"] + s(8)

    def section(titre):
        nonlocal y
        y += s(14)
        plan.append(("STATIC", titre, SS_NOPREFIX, L, y, LARG - 2 * L, s(24), _E["p_section"], None, None))
        y += s(32)

    def case(texte, cle, coche, note=None):
        nonlocal y
        plan.append(("BUTTON", texte, BS_AUTOCHECKBOX | WS_TABSTOP, L + s(2), y, LARG - 2 * L, s(24), _E["p"], None, (cle, coche)))
        y += s(26)
        if note:
            plan.append(("STATIC", note, SS_NOPREFIX, L + s(24), y - s(2), LARG - 2 * L - s(24), s(20), _E["p"], "gris", None))
            y += s(22)
        y += s(4)

    if len(_E["ecrans"]) > 1:
        section("Écrans")
        ecr = _E["ecrans"]
        lx = max(e.rect[0] + e.rect[2] for e in ecr) - min(e.rect[0] for e in ecr)
        ly = max(e.rect[1] + e.rect[3] for e in ecr) - min(e.rect[1] for e in ecr)
        haut_schema = max(s(110), min(s(220), int((LARG - 2 * L - s(20)) * ly / max(1, lx)) + s(20)))
        plan.append((CLASSE_ECRANS, "", WS_TABSTOP, L, y, LARG - 2 * L, haut_schema, None, "ecrans", None))
        y += haut_schema + s(6)
        plan.append(("STATIC", "", SS_NOPREFIX, L, y, LARG - 2 * L, s(20), _E["p"], "legende", None))
        y += s(26)
    if demarrage is not None:
        section("Démarrage")
        case("Lancer le fond d'écran au démarrage de Windows", "demarrage", demarrage)
    if autres:
        section("Autres fonds animés")
        liste = " et ".join(autres)
        case(f"Fermer {liste} et ne plus le lancer avec Windows", "autres", True,
             "Il occupe la même place derrière les icônes : les deux fonds se gêneraient.")
    y += s(12)
    haut_total = y + _E["bande"]

    style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU
    rc = W.RECT(0, 0, LARG, haut_total)
    AdjustWindowRectEx(ctypes.byref(rc), style, False, 0)
    ww, wh = rc.right - rc.left, rc.bottom - rc.top
    h = CreateWindowExW(0x40000, CLASSE, "Fond d'écran Outer Wilds", style,
                        (GetSystemMetrics(0) - ww) // 2, (GetSystemMetrics(1) - wh) // 2, ww, wh, None, None, hinst, None)
    try:                                       # barre de titre sombre assortie à l'en-tête (Windows 11)
        dwm = ctypes.WinDLL("dwmapi")
        couleur = W.DWORD(NUIT)
        dwm.DwmSetWindowAttribute(h, 35, ctypes.byref(couleur), 4)       # DWMWA_CAPTION_COLOR
        blanc = W.DWORD(BLANC)
        dwm.DwmSetWindowAttribute(h, 36, ctypes.byref(blanc), 4)         # DWMWA_TEXT_COLOR
    except Exception:
        pass
    for classe, texte, st, cx, cy, cw, ch, pol, role, cle in plan:
        c = CreateWindowExW(0, classe, texte, WS_CHILD | WS_VISIBLE | st, cx, cy, cw, ch, h, None, hinst, None)
        if pol:
            SendMessageW(c, WM_SETFONT, pol, 1)
        if role == "titre":
            _E["htitre"] = c; _E["entete"].add(c)
        elif role == "entete":
            _E["entete"].add(c)
        elif role == "gris":
            _E["gris"].add(c)
        elif role == "ecrans":
            _E["hecrans"] = c
        elif role == "legende":
            _E["hlegende"] = c; _E["gris"].add(c)
        if isinstance(cle, tuple):
            _E["cases"][cle[0]] = c
            SendMessageW(c, BM_SETCHECK, 1 if cle[1] else 0, 0)
    if "hlegende" in _E:
        _maj_legende()
    bw, bh = s(116), s(34)
    by = haut_total - _E["bande"] + (_E["bande"] - bh) // 2
    ok = CreateWindowExW(0, "BUTTON", titre_bouton, WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_OWNERDRAW,
                         LARG - L - bw, by, bw, bh, h, IDOK, hinst, None)
    annuler = CreateWindowExW(0, "BUTTON", "Annuler", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                              LARG - L - 2 * bw - s(10), by, bw, bh, h, IDCANCEL, hinst, None)
    SendMessageW(annuler, WM_SETFONT, _E["p"], 1)
    ShowWindow(h, 1)
    SetForegroundWindow(h)
    SetFocus(ok)

    msg = W.MSG()
    while not _E["fini"] and GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        # Entrée = bouton principal (le bouton dessiné à la main n'est pas « par défaut » pour Windows)
        if msg.message == WM_KEYDOWN and msg.wParam == 0x0D and u32.IsChild(h, msg.hWnd) and msg.hWnd != annuler:
            SendMessageW(h, WM_COMMAND, IDOK, 0)
            continue
        if not IsDialogMessageW(h, ctypes.byref(msg)):
            TranslateMessage(ctypes.byref(msg))
            DispatchMessageW(ctypes.byref(msg))
    for k in ("p", "p_gras", "p_titre", "p_section", "p_num", "b_nuit", "b_orange", "b_blanc", "b_bord", "b_bande"):
        DeleteObject(_E[k])
    if not _E["resultat"]:
        return None
    lu = _E.get("lu", {})
    return {"demarrage": lu.get("demarrage", False), "ecrans": dict(_E["actifs"]), "autres": lu.get("autres", False)}


if __name__ == "__main__":        # aperçu : python dialogue_win.py
    print(fenetre(demarrage=True, autres=["Wallpaper Engine"], ecrans=[
        Ecran("a", "Q27G2SG4", "2560 × 1440", (0, 0, 2560, 1440), True),
        Ecran("b", "Q27G2SG4", "2560 × 1440", (2560, 0, 2560, 1440), True),
        Ecran("c", "SONY TV XV", "1920 × 1080", (5120, 0, 1920, 1080), False)]))
