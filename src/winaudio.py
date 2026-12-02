"""Sortie son Windows du Signalscope (waveOut de winmm, sans dépendance).

Imite l'objet subprocess.Popen de pw-cat utilisé par signalscope.py :
  p.stdin.write(octets float32 stéréo)  (bloque au rythme de la lecture)
  p.stdin.close(), p.wait(), p.poll(), p.kill(), p.stderr.read()
Le flottant est converti en 16 bits (accepté par tous les pilotes).
"""
import ctypes, threading, time
from ctypes import wintypes as W
import numpy as np

_winmm = ctypes.WinDLL("winmm")

WAVE_MAPPER = 0xFFFFFFFF
WHDR_DONE = 0x1
NBUF = 4                      # tampons en vol (~4 × 43 ms)


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", W.WORD), ("nChannels", W.WORD), ("nSamplesPerSec", W.DWORD),
                ("nAvgBytesPerSec", W.DWORD), ("nBlockAlign", W.WORD), ("wBitsPerSample", W.WORD),
                ("cbSize", W.WORD)]


class WAVEHDR(ctypes.Structure):
    pass


WAVEHDR._fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", W.DWORD), ("dwBytesRecorded", W.DWORD),
                    ("dwUser", ctypes.c_size_t), ("dwFlags", W.DWORD), ("dwLoops", W.DWORD),
                    ("lpNext", ctypes.POINTER(WAVEHDR)), ("reserved", ctypes.c_size_t)]

HWAVEOUT = ctypes.c_void_p
_open = _winmm.waveOutOpen
_open.argtypes = [ctypes.POINTER(HWAVEOUT), W.UINT, ctypes.POINTER(WAVEFORMATEX), ctypes.c_size_t, ctypes.c_size_t, W.DWORD]
_open.restype = W.UINT
for _n in ("waveOutPrepareHeader", "waveOutUnprepareHeader", "waveOutWrite"):
    _f = getattr(_winmm, _n)
    _f.argtypes = [HWAVEOUT, ctypes.POINTER(WAVEHDR), W.UINT]
    _f.restype = W.UINT
_winmm.waveOutReset.argtypes = [HWAVEOUT]
_winmm.waveOutClose.argtypes = [HWAVEOUT]


class _NoErr:
    def read(self):
        return b""


class Player:
    def __init__(self, rate=48000, channels=2):
        fmt = WAVEFORMATEX(1, channels, rate, rate * channels * 2, channels * 2, 16, 0)
        self.h = HWAVEOUT()
        err = _open(ctypes.byref(self.h), WAVE_MAPPER, ctypes.byref(fmt), 0, 0, 0)
        if err:
            raise OSError(f"waveOutOpen : erreur {err}")
        self.lock = threading.Lock()
        self.queue = []           # [(WAVEHDR, tampon)] dans l'ordre d'envoi
        self.closed = False
        self.stdin = self
        self.stderr = _NoErr()

    def _reap(self, keep):
        """Libère les tampons joués ; attend tant qu'il en reste plus de `keep`."""
        while True:
            with self.lock:
                if self.closed:
                    return False
                while self.queue and self.queue[0][0].dwFlags & WHDR_DONE:
                    hdr, _ = self.queue.pop(0)
                    _winmm.waveOutUnprepareHeader(self.h, ctypes.byref(hdr), ctypes.sizeof(hdr))
                if len(self.queue) <= keep:
                    return True
            time.sleep(0.005)

    def write(self, data):
        pcm = (np.clip(np.frombuffer(data, np.float32), -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
        if not self._reap(NBUF - 1):
            raise BrokenPipeError("sortie son fermée")
        buf = ctypes.create_string_buffer(pcm, len(pcm))
        hdr = WAVEHDR()
        hdr.lpData = ctypes.cast(buf, ctypes.c_void_p)
        hdr.dwBufferLength = len(pcm)
        with self.lock:
            if self.closed:
                raise BrokenPipeError("sortie son fermée")
            _winmm.waveOutPrepareHeader(self.h, ctypes.byref(hdr), ctypes.sizeof(hdr))
            _winmm.waveOutWrite(self.h, ctypes.byref(hdr), ctypes.sizeof(hdr))
            self.queue.append((hdr, buf))
        return len(data)

    def close(self):
        """Fin du flux : on laisse jouer ce qui reste, puis on ferme."""
        self._reap(0)
        self.kill()

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0 if self.closed else None

    def kill(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            _winmm.waveOutReset(self.h)
            for hdr, _ in self.queue:
                _winmm.waveOutUnprepareHeader(self.h, ctypes.byref(hdr), ctypes.sizeof(hdr))
            self.queue.clear()
            _winmm.waveOutClose(self.h)
