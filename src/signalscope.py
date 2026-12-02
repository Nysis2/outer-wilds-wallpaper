"""Signalscope : quand la caméra zoome sur un astre, le signal de cet astre joue
doucement, en fondu (comme le Signalscope du jeu pointé dessus) ; retour à la vue
d'ensemble = fondu de sortie.

Correspondance tirée des données du jeu (AudioSignal -> OWAudioSource._audioLibraryClip
-> AudioLibrary de sharedassets0) :
  Lune d'Âtrebois (attlerock) : Esker, sifflet       (Signal_Whistling, 2300)
  Sablière Braise (ember)     : Chert, tambours      (Signal_Drums, 2301, CaveTwin)
  Sablière Noire (ash)        : Chert aussi (on l'entend depuis la jumelle)
  Cravité (bh)                : Riebeck, banjo       (Signal_Banjo, 2302)
  Léviathe (gd)               : Gabbro, flûte        (Signal_Flute, 2303)
  Sombronces (db)             : Feldspar, harmonica  (Signal_Harmonica, 2304)
  Âtrebois (th)               : air du feu de camp   (Signal_HideAndSeek des enfants, 106)
  Lune quantique (qm)         : signal quantique     (Signal_Quantum, 2424)
  Satellite (sat)             : radio du satellite   (Signal_Radio, 1842)
  Œil de l'univers (eye)      : les cinq voyageurs ensemble (écart : comme la fin du jeu)
  L'Inconnu (stranger, ring)  : le Prisonnier, son instrument (TravelerPrisoner 2910,
                                « OW_TravelerTheme_newtraveler », 41,74 s comme les autres ;
                                choix de nico le 09/11, avant : musique de la rivière)
  Soleil (sun)                : rien au zoom par défaut ; chaque cran de molette en arrière
                                ajoute un voyageur, de l'intérieur vers l'extérieur (Sablières,
                                Lune d'Âtrebois, Cravité, Léviathe, Sombronces), puis le
                                Prisonnier en dernier (choix de nico, 09/11)
Les cinq pistes des voyageurs font toutes 41,74 s et se superposent : la tête de lecture
suit une horloge commune, donc passer d'un astre à l'autre garde le morceau en mesure.

Sons : $OW_ASSETS/extra/audio/*.wav (extraits de la copie Steam, usage perso).
Sortie : mixage numpy envoyé à pw-cat (PipeWire) sur son entrée standard ; pw-cat ne
tourne que pendant qu'un son joue.
Variables : OW_SIGNAL=0 (coupé), OW_SIGNAL_VOL (volume, défaut 0,35).
Une erreur audio ne doit jamais arrêter le fond : tout est rattrapé et écrit dans le journal.
"""
import os, sys, time, threading, subprocess, wave
import numpy as np

RATE = 48000
BLOCK = 2048                      # images par écriture (~43 ms)
FADE_IN, FADE_OUT = 1.5, 2.0      # s
VOL = float(os.environ.get("OW_SIGNAL_VOL", "0.35") or 0.35)
ENABLED = os.environ.get("OW_SIGNAL", "1") != "0"
AUDIO = os.path.join(os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies")),
                     "extra", "audio")

TRAVELERS = ["whistling", "drums", "banjo", "flute", "harmonica"]
SIGNALS = {
    "attlerock": ["whistling"], "ember": ["drums"], "ash": ["drums"], "bh": ["banjo"],
    "gd": ["flute"], "db": ["harmonica"], "th": ["campfire"], "qm": ["quantum"],
    "sat": ["radio"], "eye": TRAVELERS, "stranger": ["prisoner"], "ring": ["prisoner"],
}
SUN_ORDER = ["drums", "whistling", "banjo", "flute", "harmonica", "prisoner"]   # un par cran
import sim as _sim
if not _sim.DLC:                  # jeu de base : le Prisonnier (Echoes of the Eye) ne joue jamais
    SIGNALS = {k: v for k, v in SIGNALS.items() if k not in _sim.DLC_BODIES}
    SUN_ORDER = [n for n in SUN_ORDER if n != "prisoner"]


def log(msg):
    print(f"signalscope : {msg}", flush=True)


def load_wav(path):
    """WAV 16 bits -> float32 (n, 2) à 48 kHz."""
    with wave.open(path) as w:
        ch, rate, n = w.getnchannels(), w.getframerate(), w.getnframes()
        a = np.frombuffer(w.readframes(n), "<i2").astype(np.float32) / 32768.0
    a = a.reshape(-1, ch)
    if ch == 1:
        a = np.repeat(a, 2, 1)
    a = a[:, :2]
    if rate != RATE:              # rééchantillonnage linéaire (44,1 -> 48 kHz)
        m = int(round(len(a) * RATE / rate))
        x = np.linspace(0, len(a) - 1, m)
        a = np.stack([np.interp(x, np.arange(len(a)), a[:, c]) for c in range(2)], 1).astype(np.float32)
    return np.ascontiguousarray(a)


class Signalscope:
    def __init__(self):
        self.ok = ENABLED
        self.clips = {}           # nom -> tableau (n, 2)
        self.gain = {}            # nom -> gain actuel (0..1)
        self.want = set()         # pistes voulues
        self.target = None
        self.t0 = time.monotonic()   # horloge commune des pistes
        self.lock = threading.Lock()
        self.proc = None
        self.thread = None
        self.pos = 0
        self.running = False      # flux pw-cat en cours (protégé par lock)
        if not self.ok:
            log("coupé (OW_SIGNAL=0)")

    def clip(self, name):
        if name not in self.clips:
            self.clips[name] = load_wav(os.path.join(AUDIO, name + ".wav"))
        return self.clips[name]

    def set_target(self, body):
        """Astre visé par la caméra (None = vue d'ensemble)."""
        if not self.ok or body == self.target:
            return
        self.target = body
        try:
            names = SIGNALS.get(body, [])
            for n in names:
                self.clip(n)
            with self.lock:
                self.want = set(names)
                for n in names:
                    self.gain.setdefault(n, 0.0)
                if names:
                    self._ensure_running()      # sous le verrou : pas de course avec la fin du flux
            if names:
                log(f"{body} -> {', '.join(names)}")
        except Exception as e:                 # sons absents, etc. : on coupe proprement
            log(f"désactivé ({e})")
            self.ok = False

    def sun_zoom(self, steps):
        """Zoom sur le Soleil : steps = crans de molette en arrière depuis le cadrage par défaut."""
        if not self.ok or self.target != "sun":
            return
        names = set(SUN_ORDER[:max(0, min(int(steps), len(SUN_ORDER)))])
        if names == self.want:
            return
        try:
            for n in names:
                self.clip(n)
            with self.lock:
                self.want = names
                for n in names:
                    self.gain.setdefault(n, 0.0)
                if names:
                    self._ensure_running()
            log(f"soleil, {len(names)} voyageur(s)")
        except Exception as e:
            log(f"désactivé ({e})")
            self.ok = False

    def _ensure_running(self):
        if self.running:
            return
        self.running = True
        if os.name == "nt":       # Windows : waveOut (winaudio.py imite le Popen de pw-cat)
            import winaudio
            self.proc = winaudio.Player(RATE, 2)
            self.pos = int((time.monotonic() - self.t0) * RATE)
            self.thread = threading.Thread(target=self._run, args=(self.proc,), daemon=True)
            self.thread.start()
            return
        self.proc = subprocess.Popen(
            ["pw-cat", "--playback", "--raw", "--format", "f32", "--rate", str(RATE), "--channels", "2",
             "--latency", "100ms", "--media-role", "Music",
             "-P", "media.name=Signalscope,application.name=Fond Outer Wilds", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        # tête de lecture calée une fois sur l'horloge commune, puis compteur continu
        self.pos = int((time.monotonic() - self.t0) * RATE)
        self.thread = threading.Thread(target=self._run, args=(self.proc,), daemon=True)
        self.thread.start()

    def _mix(self, frames):
        """Bloc suivant : chaque piste lue à l'horloge commune, gains en rampe."""
        pos0 = self.pos
        self.pos += frames
        out = np.zeros((frames, 2), np.float32)
        with self.lock:
            items = list(self.gain.items())
            want = set(self.want)
        alive = False
        for name, g in items:
            goal = 1.0 if name in want else 0.0
            step = frames / RATE / (FADE_IN if goal > g else FADE_OUT)
            g1 = min(goal, g + step) if goal > g else max(goal, g - step)
            if g > 0.0 or g1 > 0.0:
                c = self.clips[name]
                idx = (pos0 + np.arange(frames)) % len(c)
                ramp = np.linspace(g, g1, frames, dtype=np.float32)
                ramp = ramp * ramp * (3 - 2 * ramp)           # fondu doux
                out += c[idx] * ramp[:, None]
            with self.lock:
                if g1 <= 0.0 and name not in self.want:
                    self.gain.pop(name, None)
                else:
                    self.gain[name] = g1
            alive = alive or g1 > 0.0 or goal > 0.0
        n = max(1, len([1 for nm, _ in items if nm in want]))
        out *= VOL / np.sqrt(n)               # l'Œil (5 pistes) pas 5 fois plus fort
        return np.clip(out, -1.0, 1.0), alive

    def _run(self, proc):
        try:
            while True:
                buf, alive = self._mix(BLOCK)
                if not alive:
                    with self.lock:
                        if not self.want:
                            self.running = False
                            break
                    continue
                proc.stdin.write(buf.tobytes())     # bloque au rythme de la lecture
            proc.stdin.close()
            proc.wait(timeout=3)
        except Exception as e:
            err = b""
            try:
                err = proc.stderr.read() if proc.poll() is not None else b""
            except Exception:
                pass
            log(f"lecture interrompue ({e}) {err.decode(errors='replace').strip()[:200]}")
            with self.lock:
                self.running = False
            try:
                proc.kill()
            except Exception:
                pass

    def stop(self):
        with self.lock:
            self.want = set(); self.gain.clear()
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.kill()
            except Exception:
                pass


if __name__ == "__main__":        # essai : python signalscope.py ASTRE [secondes]
    s = Signalscope()
    s.set_target(sys.argv[1] if len(sys.argv) > 1 else "bh")
    time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 4.0)
    s.set_target(None)
    s.thread.join(timeout=FADE_OUT + 2)
    print("fin, pw-cat :", s.proc.poll())
