"""Essai de la préparation avec ses fenêtres (dans un bureau virtuel Wine) :
  explorer /desktop=owprep3,1920x1080 C:\\py312\\python.exe test_preparation.py EXE SORTIE_DIR
Répond « Non » à la question sur l'extension, photographie la fenêtre de progression, attend la capture."""
import ctypes, os, subprocess, sys, time
from ctypes import wintypes as W
u32, g32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
u32.FindWindowW.restype = W.HWND; u32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
u32.GetDlgItem.restype = W.HWND; u32.GetDlgItem.argtypes = [W.HWND, ctypes.c_int]
u32.SendMessageW.restype = ctypes.c_ssize_t; u32.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.FindWindowExW.restype = W.HWND; u32.FindWindowExW.argtypes = [W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR]
u32.GetDC.restype = W.HDC; u32.GetDC.argtypes = [W.HWND]
g32.CreateCompatibleDC.restype = W.HDC; g32.CreateCompatibleDC.argtypes = [W.HDC]
g32.CreateCompatibleBitmap.restype = W.HBITMAP; g32.CreateCompatibleBitmap.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int]
g32.SelectObject.restype = W.HANDLE; g32.SelectObject.argtypes = [W.HDC, W.HANDLE]
g32.BitBlt.argtypes = [W.HDC] + [ctypes.c_int] * 4 + [W.HDC, ctypes.c_int, ctypes.c_int, W.DWORD]
g32.GetDIBits.argtypes = [W.HDC, W.HBITMAP, W.UINT, W.UINT, ctypes.c_void_p, ctypes.c_void_p, W.UINT]
TITRE = "Fond d'écran Outer Wilds"
exe, out = sys.argv[1], sys.argv[2]
log = open(os.path.join(out, "test_preparation.log"), "w", encoding="utf-8")
def note(*a): print(*a, file=log, flush=True)
def photo(nom, w=0, h=0):
    w, h = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    from PIL import Image
    dc = u32.GetDC(None); m = g32.CreateCompatibleDC(dc); b = g32.CreateCompatibleBitmap(dc, w, h); g32.SelectObject(m, b)
    g32.BitBlt(m, 0, 0, w, h, dc, 0, 0, 0x00CC0020)
    bi = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4); g32.GetDIBits(m, b, 0, h, buf, bi, 0)
    Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB").save(os.path.join(out, nom))
p = subprocess.Popen([exe, "--fenetre", "800x225", "--capture", os.path.join(out, "win_sansdlc.png"), "700"])
t0 = time.time(); etape = 0
while p.poll() is None and time.time() - t0 < 300:
    h = u32.FindWindowW("#32770", TITRE)
    if h and etape == 0 and u32.GetDlgItem(h, 7):          # boîte Oui / Non
        time.sleep(1); photo("prep_question.png"); note("question vue")
        u32.SendMessageW(u32.GetDlgItem(h, 7), 0x00F5, 0, 0); etape = 1; note("répondu Non")
    elif h and etape == 1:
        bar = u32.FindWindowExW(h, None, "msctls_progress32", None)
        if bar:
            pos = u32.SendMessageW(bar, 0x408, 0, 0); note("progression", pos, round(time.time() - t0, 1))
            if pos > 300 and etape == 1: photo("prep_progression.png"); etape = 2
    elif h and etape == 2:
        bar = u32.FindWindowExW(h, None, "msctls_progress32", None)
        if bar and u32.SendMessageW(bar, 0x408, 0, 0) > 700: time.sleep(0.5); photo("prep_progression2.png"); etape = 3
    time.sleep(0.3)
note("fin, code", p.poll(), round(time.time() - t0, 1))
