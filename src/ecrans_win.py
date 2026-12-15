"""Écrans : leur vrai nom (« SONY TV XV », « Q27G2SG4 »…) et le choix de ceux qui reçoivent le fond.

Le choix est rangé dans %LOCALAPPDATA%\\OuterWildsWallpaper\\reglages.json, clé « ecrans_exclus » :
une liste de {"nom": ..., "id": ...}. « id » est le chemin du moniteur donné par Windows (il ne change
pas quand les numéros DISPLAY1, DISPLAY2… sont redistribués) ; on peut éditer le fichier à la main
(fond arrêté), ou passer par l'icône près de l'horloge > Écrans.
"""
import ctypes, traceback
from ctypes import wintypes as W


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", W.DWORD), ("HighPart", W.LONG)]


class PATH_SOURCE(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32), ("statusFlags", ctypes.c_uint32)]


class PATH_TARGET(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32),
                ("outputTechnology", ctypes.c_uint32), ("rotation", ctypes.c_uint32), ("scaling", ctypes.c_uint32),
                ("refreshNum", ctypes.c_uint32), ("refreshDen", ctypes.c_uint32), ("scanLineOrdering", ctypes.c_uint32),
                ("targetAvailable", W.BOOL), ("statusFlags", ctypes.c_uint32)]


class PATH_INFO(ctypes.Structure):
    _fields_ = [("sourceInfo", PATH_SOURCE), ("targetInfo", PATH_TARGET), ("flags", ctypes.c_uint32)]


class MODE_INFO(ctypes.Structure):
    _fields_ = [("infoType", ctypes.c_uint32), ("id", ctypes.c_uint32), ("adapterId", LUID), ("data", ctypes.c_byte * 48)]


class INFO_HEADER(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("size", ctypes.c_uint32), ("adapterId", LUID), ("id", ctypes.c_uint32)]


class SOURCE_NAME(ctypes.Structure):
    _fields_ = [("header", INFO_HEADER), ("viewGdiDeviceName", W.WCHAR * 32)]


class TARGET_NAME(ctypes.Structure):
    _fields_ = [("header", INFO_HEADER), ("flags", ctypes.c_uint32), ("outputTechnology", ctypes.c_uint32),
                ("edidManufactureId", ctypes.c_uint16), ("edidProductCodeId", ctypes.c_uint16),
                ("connectorInstance", ctypes.c_uint32), ("monitorFriendlyDeviceName", W.WCHAR * 64),
                ("monitorDevicePath", W.WCHAR * 128)]


def noms():
    """{« \\\\.\\DISPLAY1 » : (nom lisible, identifiant stable)} pour les écrans allumés dans Windows."""
    out = {}
    try:
        u32 = ctypes.WinDLL("user32")
        n_path, n_mode = ctypes.c_uint32(), ctypes.c_uint32()
        if u32.GetDisplayConfigBufferSizes(2, ctypes.byref(n_path), ctypes.byref(n_mode)):   # QDC_ONLY_ACTIVE_PATHS
            return out
        paths, modes = (PATH_INFO * n_path.value)(), (MODE_INFO * n_mode.value)()
        if u32.QueryDisplayConfig(2, ctypes.byref(n_path), paths, ctypes.byref(n_mode), modes, None):
            return out
        for p in paths[:n_path.value]:
            src = SOURCE_NAME()
            src.header.type, src.header.size = 1, ctypes.sizeof(src)       # GET_SOURCE_NAME
            src.header.adapterId, src.header.id = p.sourceInfo.adapterId, p.sourceInfo.id
            tgt = TARGET_NAME()
            tgt.header.type, tgt.header.size = 2, ctypes.sizeof(tgt)       # GET_TARGET_NAME
            tgt.header.adapterId, tgt.header.id = p.targetInfo.adapterId, p.targetInfo.id
            if u32.DisplayConfigGetDeviceInfo(ctypes.byref(src)) or u32.DisplayConfigGetDeviceInfo(ctypes.byref(tgt)):
                continue
            gdi = src.viewGdiDeviceName
            out.setdefault(gdi, (tgt.monitorFriendlyDeviceName or "Écran", tgt.monitorDevicePath or gdi))
    except Exception:
        traceback.print_exc()
    return out


def decrire(mons):
    """mons : [(left, top, w, h, gdi, hmon)] -> [(gdi, nom, id, texte)] dans le même ordre."""
    n = noms()
    out = []
    for i, (left, top, w, h, gdi, _) in enumerate(mons, 1):
        nom, ident = n.get(gdi, ("Écran", gdi))
        out.append((gdi, nom, ident, f"Écran {i} : {nom} ({w}×{h})"))
    return out


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD),
                ("szDevice", W.WCHAR * 32)]


def moniteurs():
    """[(left, top, w, h, gdi, hmon)] triés de gauche à droite (comme wallpaper_win.monitors)."""
    u32 = ctypes.WinDLL("user32")
    out = []
    PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HMONITOR, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)

    def cb(hmon, hdc, rc, _):
        mi = MONITORINFOEXW(); mi.cbSize = ctypes.sizeof(mi)
        u32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcMonitor
        out.append((r.left, r.top, r.right - r.left, r.bottom - r.top, mi.szDevice, hmon))
        return True
    u32.EnumDisplayMonitors(None, None, PROC(cb), 0)
    return sorted(out, key=lambda m: (m[0], m[1]))


def exclus(reglages):
    return {e.get("id") for e in reglages.get("ecrans_exclus", []) if isinstance(e, dict)}


def filtrer(mons, reglages):
    """Écrans qui reçoivent le fond. Jamais aucun : si tout est exclu, on les garde tous."""
    ex = exclus(reglages)
    if not ex:
        return mons, []
    garde, retires = [], []
    for m, (gdi, nom, ident, texte) in zip(mons, decrire(mons)):
        (retires if ident in ex or gdi in ex else garde).append((m, texte))
    if not garde:
        return mons, []
    return [m for m, _ in garde], [t for _, t in retires]
