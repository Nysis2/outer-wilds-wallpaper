"""Pilote de test des interactions (à lancer sous Windows ou Wine, bureau virtuel conseillé) :
lance l'exe, simule souris/clavier/menu/écrans, et vérifie chaque réaction dans le journal.
Usage : python test_interactions.py CHEMIN\\OuterWildsWallpaper.exe RAPPORT.txt
"""
import ctypes, os, re, subprocess, sys, time
from ctypes import wintypes as W

EXE, REPORT = sys.argv[1], sys.argv[2]
LOG = os.path.join(os.environ["LOCALAPPDATA"], "OuterWildsWallpaper", "journal.txt")
u32 = ctypes.WinDLL("user32")
u32.FindWindowW.restype = W.HWND
u32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
u32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
out = open(REPORT, "w", encoding="utf-8", buffering=1)
results = []


def say(msg):
    out.write(msg + "\n")


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD),
                ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


SW, SH = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)


def send_mouse(flags, x=None, y=None, data=0):
    i = INPUT(0)
    if x is not None:
        i.u.mi.dx, i.u.mi.dy = int(x * 65535 / (SW - 1)), int(y * 65535 / (SH - 1))
        flags |= 0x8001                           # MOVE | ABSOLUTE
    i.u.mi.dwFlags, i.u.mi.mouseData = flags, ctypes.c_uint32(data).value
    u32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))


def key(vk):
    for f in (0, 2):
        i = INPUT(1)
        i.u.ki.wVk, i.u.ki.dwFlags = vk, f
        u32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))
        time.sleep(0.06)


def move(x, y):
    send_mouse(0, x, y); time.sleep(0.08)


def click(x, y):
    move(x, y)
    send_mouse(0x2); time.sleep(0.1)              # LEFTDOWN
    send_mouse(0x4); time.sleep(0.3)              # LEFTUP


def wheel(x, y, notches):
    move(x, y)
    send_mouse(0x800, data=120 * notches); time.sleep(0.4)


class Journal:
    def __init__(self):
        self.pos = os.path.getsize(LOG) if os.path.exists(LOG) else 0

    def wait(self, pattern, timeout=10.0):
        """Attend une ligne du journal (nouvelle depuis la dernière attente) qui contient pattern."""
        end = time.time() + timeout
        rx = re.compile(pattern)
        while time.time() < end:
            if os.path.exists(LOG):
                with open(LOG, encoding="utf-8", errors="replace") as f:
                    f.seek(self.pos)
                    data = f.read()
                for line in data.splitlines():
                    if rx.search(line):
                        self.pos += len(data[:data.index(line) + len(line)].encode("utf-8"))
                        return line
            time.sleep(0.2)
        return None

    def lines_since(self):
        with open(LOG, encoding="utf-8", errors="replace") as f:
            f.seek(self.pos)
            return f.read().splitlines()


def check(name, line):
    ok = line is not None
    results.append((name, ok))
    say(f"[{'OK' if ok else 'ÉCHEC'}] {name}" + (f"  ← {line.strip()}" if line else ""))
    return ok


def tray(keys):
    h = u32.FindWindowW("OuterWildsWallpaper", "Outer Wilds (messages)")
    u32.PostMessageW(h, 0x8001, 0, 0x205)         # WM_TRAY, clic droit sur l'icône
    time.sleep(1.0)
    for k in keys:
        key(k)
    time.sleep(0.8)


DOWN, UP, ENTER, SPACE = 0x28, 0x26, 0x0D, 0x20

for f in (os.path.join(os.path.dirname(LOG), "reglages.json"), LOG):   # on part d'un journal vide
    try:
        os.remove(f)
    except OSError:
        pass
J = Journal()
env = dict(os.environ, OW_TEST="1", OW_SIGNAL_VOL="0.04")
say(f"bureau virtuel {SW}×{SH}, exe {EXE}")
proc = subprocess.Popen([EXE], env=env)
check("démarrage (départ)", J.wait(r"départ \(T=", 180))
marks = {}
end = J.wait(r"repères : fin", 120)
for line in open(LOG, encoding="utf-8", errors="replace").read().splitlines():
    m = re.search(r"repère : (\S+) (\d+) (\d+)", line)
    if m:
        marks[m.group(1)] = (int(m.group(2)), int(m.group(3)))
say(f"astres repérés : {', '.join(sorted(marks))}")

# 1. clic sur le Soleil
sx, sy = marks.get("sun", (SW // 2, SH // 2))
click(sx, sy)
check("clic sur le Soleil = zoom", J.wait(r"clic : sun -> cible sun"))
time.sleep(4)                                     # le zoom dure 3 s (molette ignorée pendant le trajet)
# 2. molette : dézoom sur le Soleil (et voyageurs du Signalscope)
wheel(sx, sy, -1)
check("molette vers soi = dézoom", J.wait(r"molette : \+1, cible sun"))
wheel(sx, sy, -1)
check("Signalscope : voyageurs au dézoom du Soleil (son)", J.wait(r"signalscope : soleil, \d voyageur", 5))
wheel(sx, sy, 1)
check("molette vers l'avant = zoom", J.wait(r"molette : -1, cible sun"))
for k in range(3):                                # molette fine (souris haute résolution) : 4 × 30 = 1 cran
    send_mouse(0x800, data=30); time.sleep(0.15)
send_mouse(0x800, data=30)
check("molette fine : 4 quarts de cran = 1 cran", J.wait(r"molette : -1, cible sun", 3))
# 3. glisser
x0, y0 = SW // 2, SH // 2
move(x0, y0); send_mouse(0x2); time.sleep(0.1)
for k in range(1, 11):
    move(x0 + 40 * k, y0 + 5 * k)
send_mouse(0x4); time.sleep(0.4)
check("glisser : début", J.wait(r"glisser : début"))
check("glisser : fin", J.wait(r"glisser : fin"))
# 4. clic dans le vide = vue d'ensemble
click(5, 5)
check("clic dans le vide = vue d'ensemble", J.wait(r"clic : vide -> cible None"))
time.sleep(4)
# 5. molette sur un astre en vue d'ensemble = zoom dessus
other = next((b for b in ("gd", "th", "bh", "db", "ash", "ember") if b in marks), None)
if other:
    wheel(*marks[other], 1)
    check(f"molette sur {other} en vue d'ensemble", J.wait(r"molette : -1, cible None"))
    time.sleep(4)
    click(5, 5)
    J.wait(r"clic : vide")
    time.sleep(4)
# 6. Lune quantique + Espace deux fois
def refresh_marks():
    """Positions actuelles (les astres bougent) : demandées à l'exe en mode test."""
    h = u32.FindWindowW("OuterWildsWallpaper", "Outer Wilds (messages)")
    u32.PostMessageW(h, 0x8002, 0, 0)
    J.wait(r"repères : fin", 60)
    with open(LOG, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    last = max(i for i, l in enumerate(lines) if "repères : fin" in l)
    first = max((i for i, l in enumerate(lines[:last]) if "repères : fin" in l), default=-1)
    new = {}
    for l in lines[first + 1:last]:
        m = re.search(r"repère : (\S+) (\d+) (\d+)", l)
        if m:
            new[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return new


marks = refresh_marks()
if "qm" in marks:
    click(*marks["qm"])
    if check("clic sur la Lune quantique", J.wait(r"clic : qm -> cible qm")):
        time.sleep(0.5)
        time.sleep(3.5)
        key(SPACE); time.sleep(0.12); key(SPACE)
        check("Espace ×2 = saut de la Lune (ou refus motivé)", J.wait(r"saut manuel :", 5))
    click(5, 5)
    J.wait(r"clic : vide")
else:
    say("[--] Lune quantique pas visible à cet instant : saut manuel non testé")
# 7. menu de l'icône
tray([DOWN, ENTER])
check("menu → Pause", J.wait(r"pause : oui"))
time.sleep(1.0)
tray([DOWN, ENTER])
check("menu → reprise", J.wait(r"pause : non"))
tray([DOWN, DOWN, ENTER])
check("menu → son coupé", J.wait(r"son : non"))
tray([DOWN, DOWN, ENTER])
check("menu → son remis", J.wait(r"son : oui"))
tray([DOWN, DOWN, DOWN, ENTER])
check("menu → démarrer avec Windows", J.wait(r"démarrage avec Windows : oui"))
tray([DOWN, DOWN, DOWN, ENTER])
check("menu → plus de démarrage avec Windows", J.wait(r"démarrage avec Windows : non"))
# 8. second lancement refusé
p2 = subprocess.Popen([EXE], env=dict(os.environ))
check("second lancement refusé", J.wait(r"déjà lancé", 30))
p2.wait(10)
# 9. fenêtre agrandie par-dessus = écran plus dessiné
si = subprocess.STARTUPINFO()
si.dwFlags, si.wShowWindow = 1, 3                 # SW_MAXIMIZE
note = subprocess.Popen(["notepad.exe"], startupinfo=si)
check("fenêtre agrandie : écran caché", J.wait(r"caché \(plus dessiné\)", 8))
note.kill()
check("fenêtre fermée : écran visible", J.wait(r": visible", 8))
# 10. changement d'écran = relance sans revenir au début
h = u32.FindWindowW("OuterWildsWallpaper", "Outer Wilds (messages)")
u32.PostMessageW(h, 0x7E, 32, 0)                  # WM_DISPLAYCHANGE
check("changement d'écran : relance", J.wait(r"écrans modifiés : relance", 5))
line = J.wait(r"départ \(T=", 180)
check("relance : reprise en cours de boucle", line if line and not re.search(r"T=[0-4]\.", line) else None)
J.wait(r"repères : fin", 120)
# 11. Quitter
tray([UP, ENTER])
check("menu → Quitter", J.wait(r"^quitter", 5))
time.sleep(2)
check("plus aucune fenêtre après Quitter",
      "ok" if not u32.FindWindowW("OuterWildsWallpaper", "Outer Wilds (messages)") else None)
errs = [l for l in open(LOG, encoding="utf-8", errors="replace").read().splitlines() if "Traceback" in l or "erreur" in l]
check("aucune erreur dans le journal", None if errs else "ok")
for l in errs[:10]:
    say("   " + l)
say(f"\n{sum(ok for _, ok in results)}/{len(results)} réussis")
out.close()
