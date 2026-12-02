"""Chronologie de la boucle de 22 minutes et positions des astres.

Mêmes valeurs que le shader d'origine (tirées du jeu, voir NOTES.md) :
orbites circulaires coplanaires, l'Intrus sur son orbite de Kepler à la
vitesse du jeu, tout le reste ralenti par K. Coordonnées Unity (Y en haut).
"""
import math
import numpy as np

CYCLE = 1368.0      # 22:00 + effondrement + supernova + noir


def _dlc_owned():
    """Echoes of the Eye possédé ? OW_DLC=0/1 force ; sinon $OW_ASSETS/dlc.json (écrit par
    l'outil d'extraction : {"dlc": false} si seul le jeu de base est possédé) ; sinon oui.
    Sans DLC : rien de l'extension n'est montré ni joué (l'Inconnu et sa coque, le Prisonnier,
    les itinéraires du vaisseau vers l'Inconnu), comme le jeu (SetActiveOnDLC sur RingWorld_Body
    et StaticRing_Body). Le satellite de cartographie est du jeu de base : il reste."""
    import os, json
    v = os.environ.get("OW_DLC")
    if v in ("0", "1"):
        return v == "1"
    f = os.path.join(os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies")), "dlc.json")
    try:
        return bool(json.load(open(f, encoding="utf-8")).get("dlc", True))
    except (OSError, ValueError):
        return True


DLC = _dlc_owned()
DLC_BODIES = ("stranger", "ring")
K = 1.0             # vitesse des orbites (1 = vitesse du jeu)
HALFW = 23800.0     # demi-largeur visible (m)
ELEV = 0.26         # inclinaison de la vue au-dessus du plan (rad)

# Grossissement des astres (les orbites autour du Soleil restent à l'échelle)
S = dict(tw=1.0, th=1.0, bh=1.0, gd=1.0, db=1.0, il=1.0, qm=1.0, opc=1.0, st=1.0, wh=1.0)   # vraie échelle (choix de nico, 28/10)
S_M = 1.0           # distances des lunes à leur planète

TAU = 2 * math.pi


def h11(p):
    p = (p * 0.1031) % 1.0
    p *= p + 33.33
    p *= p + p
    return p % 1.0


def smoothstep(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def orbit(a, per, a0, direction, t):
    th = math.radians(a0) + direction * TAU * t / per
    return np.array([a * math.cos(th), 0.0, a * math.sin(th)])


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def model(pos, R=np.eye(3), scale=1.0):
    M = np.eye(4)
    M[:3, :3] = R * scale
    M[:3, 3] = pos
    return M


ZERO = np.zeros(3)


def _cross3(a, b):
    """Produit vectoriel de deux vecteurs 3D (np.cross est lent sur un seul vecteur)."""
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])


def _nrm(v):
    return math.sqrt(float(v @ v))

# Orbites circulaires (valeurs du jeu : InitialMotion + GravityVolume) :
# astre -> (primaire, rayon, période, angle de départ (°), sens). Ordre : primaire d'abord.
ORBITS = {
    "sunstation": (None, 2296, 34.6, 270, 1),
    "focal": (None, 5000, 111.1, 125, 1),
    "ash": ("focal", 250 * S["tw"], 55.5, 35, -1),
    "ember": ("focal", 250 * S["tw"], 55.5, 215, -1),
    "th": (None, 8593.1, 250.25, 280, 1),
    "attlerock": ("th", 900 * S_M, 103.2, 10, 1),
    "bh": (None, 11690.9, 397.1, 350, 1),
    "lantern": ("bh", 1000 * S_M, 114.7, 350, 1),
    "gd": (None, 16457.6, 663.3, 282, 1),
    "opc": ("gd", 1200 * S_M, 51.1, None, -1),     # angle : 147 + OPC_DPHASE (plus bas)
    "db": (None, 20000, 888.6, 100, 1),
}


def orbit_pos(k, T):
    """Position d'un astre de ORBITS à l'instant T (sans construire tout un State)."""
    parent, a, per, a0, d = ORBITS[k]
    base = orbit_pos(parent, T) if parent else ZERO
    return base + orbit(a, per, a0, d, T * K)


def curve(keys, t):
    """AnimationCurve de Unity (Hermite, clés (temps, valeur, pente entrée, pente sortie))."""
    if t <= keys[0][0]: return keys[0][1]
    if t >= keys[-1][0]: return keys[-1][1]
    for (t0, v0, _, o0), (t1, v1, i1, _) in zip(keys, keys[1:]):
        if t <= t1:
            dt = t1 - t0; u = (t - t0) / dt
            h00 = 2*u**3 - 3*u**2 + 1; h10 = u**3 - 2*u**2 + u; h01 = -2*u**3 + 3*u**2; h11 = u**3 - u**2
            return h00 * v0 + h10 * dt * o0 + h01 * v1 + h11 * dt * i1


# Courbes extraites de la scène (temps en minutes)
SAND_EMBER = [(0, 30, 0, 0), (2, 30, 0, 16.47062), (15, 244.118, 16.47062, 15.05838), (20, 310, 1.60357, 0), (22, 310, 0, 0)]
SAND_ASH = [(0, 330, 0, 0), (2, 330, 0, -15.52923), (15, 128.12, -15.52923, -10.424), (20, 76, -10.424, 0), (22, 76, 0, 0)]
LAVA = [(0, 1.15, 0, 0), (5, 1.15, 0, -0.01167), (20, 0.975, -0.01167, 0), (22, 0.975, 0, 0)]


def angle_axis(axis, a):
    """Quaternion.AngleAxis de Unity (radians) en matrice 3×3."""
    axis = axis / np.linalg.norm(axis)
    x, y, z = axis * math.sin(a / 2); w = math.cos(a / 2)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def from_to(a, b):
    """Plus petite rotation qui amène la direction a sur b."""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    c = np.cross(a, b); s_ = np.linalg.norm(c); d = float(np.dot(a, b))
    if s_ < 1e-9:
        return np.eye(3) if d > 0 else angle_axis(np.array([0.0, 1, 0]), math.pi)
    # angle_axis suit la convention Unity (main gauche) : on cherche le signe qui marche
    for sgn in (1, -1):
        M = angle_axis(c, sgn * math.atan2(s_, d))
        if np.allclose(M @ a, b, atol=1e-6): return M
    return np.eye(3)


def _load_bodies():
    import json, os
    f = os.path.join(os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies")), "bodies.json")
    try:
        d = json.load(open(f))
    except OSError:
        return {"rot": {}, "pos": {}, "target0": {}}
    rot = {k: np.array(v["rot"]) for k, v in d["bodies"].items()}
    pos = {k: np.array(v["pos"]) for k, v in d["bodies"].items()}
    tgt = {"sunstation": -pos["sunstation"], "comet": -pos["comet"], "attlerock": pos["th"] - pos["attlerock"]}
    return {"rot": rot, "pos": pos, "target0": tgt, "scene_roots": d.get("scene_roots", {}),
            "opc_launch": d.get("opc_launch", {})}


BODY0 = _load_bodies()


def R0(k):
    return BODY0["rot"].get(k, np.eye(3))


# Rotation propre : (vitesse angulaire rad/s, axe local) — InitialMotion
SPIN = {"th": (-0.01, np.array([0.0, 1, 0])), "bh": (0.02, np.array([0.0, 1, 0])),
        "ember": (0.05, np.array([0.0, 1, 0])), "ash": (0.07, np.array([0.0, 1, 0])),
        "lantern": (-0.2, np.array([0.0, -0.5, 0.5]))}

# Débris du canon : RandomAngularVelocity (0,05 à 0,15 rad/s, axe au hasard ; tirage fixe)
def _tumble():
    rng = np.random.default_rng(1404)
    out = {}
    for k in ("barrel", "muzzle"):
        a = rng.normal(size=3); out[k] = (float(rng.uniform(0.05, 0.15)), a / np.linalg.norm(a))
    return out
TUMBLE = _tumble()

# Lune quantique : orbites possibles (QuantumOrbit) : (astre, rayon, gravité de surface, rayon de surface)
QM_STATES = [("ember", 1700, 8.0, 200), ("th", 1100, 12.0, 250), ("bh", 1400, 10.0, 300),
             ("gd", 1500, 24.2, 900), ("db", 1500, 5.0, 650), (None, 0, 0, 0)]   # 5 = l'Œil : elle quitte le système

# --- L'Œil de l'univers (état 5 de la Lune quantique) ---
# Jeu : dans la scène du système solaire, l'état 5 est une QuantumOrbit posée sur
# Sun_Body (rayon 30 km, dans le plan : onUnitSphere.y = 0) et l'Œil n'y existe pas ;
# il est dans sa propre scène (EyeOfTheUniverse, level2) : corps EyeOfTheUniverse_Body,
# planète « SixthPlanet » (sphère de 212 m + disque de nuages de 5,8 km avec un
# tourbillon au centre), et une copie de la Lune (QuantumMoonProxy_Root) qui tourne à
# 6000 m autour, à 1°/s (EyeProxyQuantumMoon). Le Soleil y est une petite sphère
# (DistantSun : 50 m de rayon à 32 079 m, côté -Z).
# Ici (écart voulu par nico, 05/11/2026) : l'Œil est un vrai astre, posé loin du
# système, côté -Z (dans le dos de la caméra de la vue d'ensemble : de là-bas on voit
# le système devant soi), à la distance où notre Soleil (2 km) a la même taille
# apparente que le DistantSun du jeu ; toute sa scène est tournée de 180° pour que le
# Soleil reste de son côté -Z. À l'état 5 la Lune tourne autour de lui comme dans sa
# scène. Il n'est dessiné que si la caméra a suivi la Lune jusque-là (camera.py),
# jamais dans la vue d'ensemble (hors champ et hors profondeur de toute façon).
EYE_DIST = 2000.0 * 32079.0 / 50.0                 # ~1 283 km
EYE_POS = np.array([0.0, 0.0, -EYE_DIST])
EYE_R = 5760.0                                     # rayon du disque de nuages (CloudLayer)
# 180° (scène retournée) puis SixthPlanet_Root : quaternion (0, 0.9987, 0, 0.0518), ≈ 174° autour de Y
EYE_ROT = rot_y(math.pi) @ rot_y(2 * math.atan2(0.99865973, 0.05175692))
EYE_MOON_R = 6000.0                                # QuantumMoonProxy_Root
EYE_MOON_W = math.radians(1.0)                     # transform.Rotate(up, 1°/s)


# Saut = clignement des yeux (nico, 08/11/2026) : la Lune ne voyage plus, elle se
# téléporte pendant que « nos 4 yeux » sont fermés, comme dans le jeu (elle ne bouge
# que quand on ne la regarde pas). Animation du jeu (PlayerCameraEffectController) :
# fermeture linéaire (CloseEyes), puis réveil avec _fastWakeCurve sur _wakeLength = 2 s
# (les yeux s'ouvrent, puis deux demi-clignements). Le masque (deux fentes) est dans
# post.glsl (FINAL) ; ici seulement l'ouverture 0..1.
QM_CLOSE = 0.3         # fermeture des yeux avant le saut (s)
QM_WAKE = 2.0          # _wakeLength
# _fastWakeCurve (AnimationCurve du jeu) : (temps, valeur, pente entrante, pente sortante)
QM_WAKE_CURVE = [(0.0, -0.004, 0.0, 0.0), (0.1, -0.004, 0.0, 11.728), (0.35, 0.996, -0.038, 0.0),
                 (0.48, 0.996, 0.0, -0.391), (0.575, 0.209, -16.5, 20.532), (0.695, 1.0, 0.078, 0.121),
                 (0.71, 1.002, 0.121, 0.004), (0.8, 0.2, -11.608, 17.818), (0.89, 1.004, 0.055, -0.066),
                 (1.0, 0.996, 0.0, 0.0)]
QM_EYE_NEAR = 30000.0  # à moins de 30 km de l'Œil : cachée dans la vue d'ensemble


# Sauts manuels (nico, 05/11/2026 : espace deux fois quand la caméra suit la Lune) :
# instants de boucle, pour la boucle QM_MANUAL_LOOP seulement (remis à zéro au
# changement de boucle, voir set_loop). Le temps de la Lune reste une fonction de T :
# State(T) relit ce registre (les deux écrans partagent le même processus).
QM_MANUAL = []
QM_MANUAL_LOOP = None
# Pas de clignement pendant la fin de boucle (nico, 08/11/2026) : effondrement du Soleil
# à 1320 s, supernova à 1330 s. Aucun saut (naturel ou manuel) dont le clignement
# toucherait [QM_QUIET, fin] : la Lune reste où elle est jusqu'au noir.
QM_QUIET = 1310.0
QM_MANUAL_END = QM_QUIET - 2.0 - 0.3   # QM_QUIET - QM_WAKE - QM_CLOSE


def _qm_draw(key, t, state):
    """Nouvel état tiré comme dans le jeu : jamais le même ; plus les Jumelles
    (état 0) dans les 7 dernières minutes."""
    lo = 1 if (t > 1320 - 420) else 0
    n = lo + int(h11(key * 7.13 + 3) * (5 - lo))       # Random.Range(lo, 5)
    return n + 1 if n >= state else n


def _qm_dur(t, seg):
    """Durée du segment (2 à 4 min) ; sans fin si le saut tomberait trop près de la fin."""
    d = 120 + 120 * h11(seg * 3.7 + 1.3)
    return d if t + d + QM_WAKE <= QM_QUIET else math.inf


def _qm_segments(T):
    """(début, clé, état) du segment courant et du précédent (None au début de boucle).
    La clé sert de graine (0, 1, 2… pour les sauts naturels ; après un saut manuel à
    l'instant m : 500 + 1,37·m, puis +1 à chaque saut naturel, le calendrier repartant de m)."""
    t, seg, state = 0.0, 0, 1          # au début de la boucle elle est autour d'Âtrebois (Timber Hearth)
    prev = None
    manual = [m for m in QM_MANUAL if m <= T]
    while True:
        dur = _qm_dur(t, seg)
        man = [m for m in manual if t < m < t + dur]
        if man:                                    # saut manuel avant le saut naturel
            m = man[0]
            prev = (t, seg, state)
            t, seg = m, 500.0 + 1.37 * m
            state = _qm_draw(seg, t, state)
            continue
        if T < t + dur: break
        prev = (t, seg, state)
        t += dur; seg += 1
        state = _qm_draw(seg, t, state)
    return (t, seg, state), prev


def qm_manual_jump(T, loop=None):
    """Demande de saut manuel à l'instant de boucle T (boucle n° loop, par défaut celle
    de set_loop). Les yeux se ferment tout de suite, le saut a lieu QM_CLOSE s plus tard.
    Refusé pendant un clignement (ou si un saut naturel tomberait dedans) et en toute fin
    de boucle. Renvoie (accepté, raison)."""
    global QM_MANUAL, QM_MANUAL_LOOP
    if loop is None:
        loop = OPC_LOOP
    if loop != QM_MANUAL_LOOP:
        QM_MANUAL, QM_MANUAL_LOOP = [], loop
    if T >= QM_MANUAL_END:
        return False, "fin de boucle"
    m = float(T) + QM_CLOSE
    (t, seg, _), _ = _qm_segments(T)
    if qm_blink(T) < 1.0 or T - t < QM_WAKE or _qm_next(T, t, seg) < m + QM_WAKE:
        return False, "clignement en cours"
    if QM_MANUAL and m <= QM_MANUAL[-1]:
        return False, "déjà fait"
    QM_MANUAL = QM_MANUAL + [m]
    return True, "ok"


def qm_manual_dump():
    """Registre en texte (gardé lors d'une relance du programme) : « boucle:T,T… »."""
    if QM_MANUAL_LOOP is None or not QM_MANUAL:
        return ""
    return f"{QM_MANUAL_LOOP}:" + ",".join(repr(m) for m in QM_MANUAL)


def qm_manual_load(txt):
    global QM_MANUAL, QM_MANUAL_LOOP
    try:
        loop, ts = txt.split(":")
        QM_MANUAL, QM_MANUAL_LOOP = sorted(float(x) for x in ts.split(",") if x), int(loop)
    except Exception:
        pass


def _qm_orbit(T, t, seg, state, p):
    host, r, g, rs = QM_STATES[state]
    if host is None:
        # près de l'Œil : angle de départ au hasard (localEulerAngles.y = Random.Range(0, 360)), puis 1°/s
        a = TAU * h11(seg * 4.3 + 0.7) + EYE_MOON_W * (T - t)
        return EYE_POS + EYE_ROT @ (rot_y(a) @ np.array([EYE_MOON_R, 0.0, 0.0]))
    # point au hasard sur la sphère + inclinaison au hasard
    u, v_, w_ = h11(seg * 1.7 + 0.2), h11(seg * 2.3 + 0.9), h11(seg * 5.1 + 0.4)
    zc = 2 * u - 1; ph = TAU * v_
    rh = np.array([math.sqrt(1 - zc * zc) * math.cos(ph), zc, math.sqrt(1 - zc * zc) * math.sin(ph)])
    tang = np.cross(rh, [0.0, 1, 0])
    if np.linalg.norm(tang) < 1e-6: tang = np.array([1.0, 0, 0])
    tang = angle_axis(rh, TAU * w_) @ (tang / np.linalg.norm(tang))
    speed = math.sqrt(g * rs)                  # gravité linéaire : v² = g·R
    om = speed / r
    ph2 = om * (T - t)
    return p[host] + r * S_M * (math.cos(ph2) * rh + math.sin(ph2) * tang)


def _curve(keys, x):
    """AnimationCurve de Unity (tangentes non pondérées : Hermite cubique)."""
    if x <= keys[0][0]: return keys[0][1]
    for (t0, v0, _, o0), (t1, v1, i1, _) in zip(keys, keys[1:]):
        if x <= t1:
            d = t1 - t0; u = (x - t0) / d
            u2, u3 = u * u, u * u * u
            return ((2 * u3 - 3 * u2 + 1) * v0 + (u3 - 2 * u2 + u) * o0 * d
                    + (-2 * u3 + 3 * u2) * v1 + (u3 - u2) * i1 * d)
    return keys[-1][1]


def _qm_next(T, t, seg):
    """Instant du prochain saut après T (naturel, ou manuel déjà demandé)."""
    nxt = t + _qm_dur(t, seg)
    for m in QM_MANUAL:
        if T < m < nxt and m > t:
            nxt = m
    return nxt


def qm_blink(T):
    """Ouverture des yeux (1 = ouverts, 0 = fermés) autour des sauts de la Lune."""
    (t, seg, _), prev = _qm_segments(T)
    o = 1.0
    x = _qm_next(T, t, seg) - T
    if x < QM_CLOSE:
        o = max(x, 0.0) / QM_CLOSE
    if prev is not None and T - t < QM_WAKE:
        o = min(o, _curve(QM_WAKE_CURVE, (T - t) / QM_WAKE))
    return min(max(o, 0.0), 1.0)


def quantum_moon(T, p, rs=2000.0):
    """Le jeu la fait « s'effondrer » dès qu'on ne la regarde plus : nouvel astre
    tiré au hasard (jamais le même ; plus les Jumelles dans les 7 dernières
    minutes), point au hasard sur une sphère autour de lui, orbite circulaire
    d'inclinaison au hasard. Ici : un saut toutes les 2 à 4 minutes, pendant un
    clignement des yeux (qm_blink) : elle se téléporte, yeux fermés.
    Renvoie (position, infos) ; infos : visible, eye (1 près de l'Œil), at_eye,
    jump (clé du segment : change à chaque saut), blink (ouverture des yeux)."""
    (t, seg, state), _ = _qm_segments(T)
    X = _qm_orbit(T, t, seg, state, p)
    at = QM_STATES[state][0] is None
    info = dict(eye=1.0 if at else 0.0, at_eye=at, jump=seg, blink=qm_blink(T),
                visible=float(np.linalg.norm(X - EYE_POS)) > QM_EYE_NEAR)
    return X, info


# --- L'Inconnu (extension « Echoes of the Eye ») : écart volontaire demandé par nico
# (29/10/2026). Dans le jeu il reste occulté, immobile 8,4 km au-dessus du plan, et
# part à 6:45. Ici il tourne vraiment autour du Soleil : orbite elliptique de Kepler
# (même gravité que les planètes, μ = 4e8), périhélie 4,5 km côté caméra (il passe
# alors devant le disque du Soleil), aphélie 15 km derrière : à l'écran une ellipse
# bien ouverte (penchée de 20°), parcourue dans le même sens que les planètes.
# Passage occulté devant le Soleil (silhouette noire) à 2:30, dévoilement 240–420 s,
# trois tours, puis il ouvre ses voiles (SailOpening, 12 s) en orbite, et une fois
# ouvertes il part tout droit, nez devant, à l'opposé du Soleil (écart demandé par nico
# le 29/10 : garder la vitesse d'orbite le faisait glisser de côté) : la vitesse d'orbite
# s'efface en quelques secondes (virage court), poussée de 2 m/s² le long de son axe
# (jeu : 0,2 m/s², trop lent pour sortir du cadre). Rotation propre du jeu : -0,05 rad/s (axe Y).
# Coque du jeu : fer 100 % métal + peinture à 12 % -> presque noir sans reflets
# d'environnement. Écart (nico, 29/10) : métal x0,75, albédo x1,2 (x1,8 puis x3 étaient trop voyants).
STRANGER_MAT = (0.75, 1.2)
# Lance-sondes plus lisible sur le fond sombre de Léviathe (écart, nico 02/11/2026) :
# albédo x1,8 et liseré de lumière chaude sur les contours (rim, linéaire HDR)
OPC_BODIES = ("opc", "fbarrel", "fmuzzle", "barrel", "muzzle")
OPC_MAT = (1.0, 1.8)
OPC_RIM = 0.16
ST_MU = 4.0e8                         # gravité du Soleil (m³/s²)
ST_RP, ST_RA = 4500.0, 15000.0        # périhélie (> rayon final du Soleil, 4 km), aphélie
ST_A = (ST_RP + ST_RA) / 2
ST_E = (ST_RA - ST_RP) / (ST_RA + ST_RP)
ST_N = math.sqrt(ST_MU / ST_A ** 3)   # mouvement moyen (période ~5 min)
ST_TRANSIT = 150.0                    # passage au périhélie, devant le Soleil (s)
ST_PERI_SCREEN = 1100.0               # écart à l'écran du périhélie (< 2000 m : sur le disque)
ST_TILT = math.radians(20.0)          # pente de l'orbite à l'écran
_ST_TH_DEP = math.radians(120.0)      # départ : 120° après le périhélie, trois tours plus tard


def _st_time_of(th):
    E = 2 * math.atan(math.sqrt((1 - ST_E) / (1 + ST_E)) * math.tan(th / 2))
    return (E - ST_E * math.sin(E)) / ST_N


ST_DEPART = ST_TRANSIT + 3 * TAU / ST_N + _st_time_of(_ST_TH_DEP)     # ~1105 s
ST_SAIL_LEN = 12.0                    # sailDeployDuration
ST_SAILS = ST_DEPART - ST_SAIL_LEN    # voiles ouvertes au moment du départ
ST_ACC = 2.0                          # poussée au départ (m/s², jeu : 0,2)
ST_TURN = 6.0                         # durée du virage : la vitesse d'orbite s'efface (s)


def _st_frame():
    cr, cu, cd = camera()
    e2 = math.cos(ST_TILT) * cr + math.sin(ST_TILT) * cu      # grand axe, dans l'image
    down = math.sin(ST_TILT) * cr - math.cos(ST_TILT) * cu
    s_ = ST_PERI_SCREEN / ST_RP
    p = -math.sqrt(1 - s_ * s_) * cd + s_ * down              # périhélie : côté caméra, un peu en bas
    return p, e2


def _st_orbit(T):
    p, q = _st_frame()
    M = ST_N * (T - ST_TRANSIT)
    E = M
    for _ in range(30):
        E -= (E - ST_E * math.sin(E) - M) / (1 - ST_E * math.cos(E))
    b = math.sqrt(1 - ST_E ** 2)
    pos = ST_A * ((math.cos(E) - ST_E) * p + b * math.sin(E) * q)
    dE = ST_N / (1 - ST_E * math.cos(E))
    vel = ST_A * dE * (-math.sin(E) * p + b * math.cos(E) * q)
    return pos, vel


def stranger_axis(pos):
    """Axe Y local (départ, voiles à l'arrière) : à l'opposé du Soleil, comme dans le
    jeu, mais la part en profondeur est réduite (sinon on le voit trop par le bout)."""
    cd = camera()[2]
    d = pos / np.linalg.norm(pos)
    d = d - 0.65 * cd * (d @ cd)
    return d / np.linalg.norm(d)


def stranger(T):
    """Renvoie (position, axe, visibilité 0..1 hors occultation, temps des voiles, présent ?)."""
    if T < ST_DEPART:
        pos, _ = _st_orbit(T)
        axis = stranger_axis(pos)
    else:
        p0, v0 = _st_orbit(ST_DEPART)
        axis = stranger_axis(p0)
        t = T - ST_DEPART
        v_ax = max(v0 @ axis, 0.0)                    # part de la vitesse déjà dans l'axe
        v_side = v0 - (v0 @ axis) * axis              # le reste s'efface pendant le virage
        pos = (p0 + v_side * ST_TURN * (1.0 - math.exp(-t / ST_TURN))
               + (v_ax * t + 0.5 * ST_ACC * t * t) * axis)
    vis = smoothstep(240.0, 420.0, T)
    sail_t = min(max(T - ST_SAILS, 0.0), ST_SAIL_LEN)
    return pos, axis, vis, sail_t, T < 1330.0


# --- Satellite de l'espace lointain (extension) : écart demandé par nico (29/10) :
# taille réelle (1,6 m) mais tout près de la caméra, en bas à droite. La vue du fond
# est orthographique : render.py le dessine avec sa propre perspective (sat_view).
CAM_BACK = 70000.0                    # = render.CAM_BACK
SAT_FOV = 60.0                        # champ horizontal (°) de la perspective du satellite
SAT_DIST = 85.0                       # distance à la caméra (m) ; le vrai satellite fait ~6,6 m
SAT_NDC = (0.86, -0.62)               # place dans le panorama (-1..1)
SAT_ASPECT = 5120.0 / 1440.0
# Le Soleil est derrière lui (contre-jour) : nico le trouvait trop sombre (29/10) ->
# lumière imposée venant d'en haut à gauche, côté caméra.
_cr, _cu, _cd = (np.array([1.0, 0, 0]), np.array([0.0, math.cos(0.26), math.sin(0.26)]),
                 np.array([0.0, -math.sin(0.26), math.cos(0.26)]))
SAT_LIGHT = -0.55 * _cr + 0.6 * _cu - 0.6 * _cd
SAT_LIGHT_GAIN = 0.5                  # lumière imposée atténuée (trop voyant à 1)
# Plus de tour complet (nico, 29/10) : il se balance d'un côté puis de l'autre autour de
# l'axe vers le Soleil (±25°, aller-retour en 70 s).
SAT_SWAY = math.radians(25.0)
SAT_SWAY_PERIOD = 70.0
# Satellite de cartographie (le vrai, 29/10) : bras des antennes = Y local, tonneau = Z.
# Axe du tonneau vers le Soleil -> on le voit de profil, écrans compris quand il tourne.
SAT_AXIS = np.array([0.0, 0, 1])
# Balise du jeu (29/10, vérifiée dans la scène) : l'ampoule reste allumée, et le
# clignotement vient d'un halo à part, FarAwayLight_FirstPerson (MapSatelliteBlinkingLight) :
# 1 particule à la fois, durée de vie 6 s -> une pulsation toutes les 6 s. Alpha au cours
# de la vie (Color over Lifetime) : 0 jusqu'à 15 %, 0,78 à 30 %, 1 à 50 %, 0,78 à 70 %,
# 0 à 85 %. Halo Effects_SPA_Star_d, shader Particles/Additive, _Color (11,2 ; 2,46 ; 0,34)
# x couleur de départ (1 ; 0,25 ; 0,32), taille 200 m plafonnée à 2 % de la hauteur d'écran,
# placé 0,913 m au-dessus du centre (= l'ampoule).
SAT_BEACON_LIFE = 6.0
SAT_BEACON_KEYS = ((0.0, 0.0), (0.15, 0.0), (0.30, 0.7843), (0.50, 1.0), (0.70, 0.7843), (0.85, 0.0), (1.0, 0.0))
SAT_BEACON_POS = (0.0, 0.913, 0.0)
SAT_BEACON_SIZE = 0.02                 # fraction de la hauteur d'écran (m_MaxParticleSize)
SAT_BEACON_COLOR = tuple(c * (k ** 2.2) for c, k in zip((11.21, 2.458, 0.340), (1.0, 0.251, 0.322)))


def sat_beacon(T):
    """Alpha du halo de la balise (0..1), comme le dégradé du jeu (interpolation linéaire)."""
    u = (T % SAT_BEACON_LIFE) / SAT_BEACON_LIFE
    for (t0, a0), (t1, a1) in zip(SAT_BEACON_KEYS, SAT_BEACON_KEYS[1:]):
        if u <= t1:
            return a0 + (a1 - a0) * (u - t0) / (t1 - t0)
    return 0.0



def satellite(T):
    cr, cu, cd = camera()
    t = math.tan(math.radians(SAT_FOV) / 2)
    x = SAT_NDC[0] * t * SAT_DIST + 0.25 * math.sin(T * TAU / 97.0)
    y = SAT_NDC[1] * t / SAT_ASPECT * SAT_DIST + 0.15 * math.sin(T * TAU / 61.0 + 1.0)
    z = SAT_DIST + 0.6 * math.sin(T * TAU / 143.0)
    return -cd * CAM_BACK + cr * x + cu * y + cd * z



# --- Tir du lance-sondes orbital (OrbitalProbeLaunchController du jeu) ---
# Jeu : 1 s après le début de la boucle, la sonde part à 500 m/s le long de l'axe du
# canon (+ 0,1 rad/s de rotation), les deux « faux » morceaux du canon (tube et bouche,
# enfants du canon jusque-là) reçoivent 20 et 40 m/s dans le même axe, et les effets
# du tir démarrent (opc_launch.py). Plus tard, quand ces faux morceaux passent hors de
# vue du joueur (derrière Léviathe vu d'Âtrebois), le jeu les détruit et allume les
# vrais débris (CannonBarrel/CannonMuzzle, sur l'orbite du canon, 14° et 24° devant).
# Orientation du canon (Awake) : le jeu la tire au hasard à chaque boucle, en gardant
# le départ de la sonde visible pour le joueur (axe ⊥ à sa direction, 50–70° puis
# -45–0°). Écart voulu par nico (02/11/2026) : orientation tout à fait aléatoire
# (rotation uniforme, 360° dans toutes les directions), nouvelle à chaque boucle
# (graine = numéro de boucle, voir set_loop), sauf un tir droit dans Léviathe.
# Écarts : tir à 5 s au lieu de 1 s (l'image sort du noir jusqu'à 3,5 s) et orbite
# du canon (et de ses vrais débris) décalée de OPC_DPHASE pour qu'au tir il soit
# devant le milieu de Léviathe à l'écran (demande de nico ; orbite à plat vue un peu
# d'en haut : 308 m sous le centre, 1160 m devant).
OPC_LAUNCH = 5.0
# Écarts (nico, 02/11/2026) : la scène du jeu laisse 20 m de vide entre le corps
# (OPC_Base_Proxy, jusqu'à z = 78 m) et le tronçon (dès 98 m) ; de loin le canon
# paraissait déjà cassé ; sur l'axe le corps s'arrête vers 55 m (bout avant décentré) ->
# fausses pièces avancées de 40 m. Un faux morceau
# qui n'est pas passé derrière Léviathe FAKE_MAX s après le tir s'efface en FAKE_FADE s.
OPC_GAP_FIX = 40.0
FAKE_MAX, FAKE_FADE = 45.0, 3.0
FAKE_RAD = {"barrel": 102.0, "muzzle": 68.0}   # demi-taille des morceaux (m)
OPC_DPHASE = 158.2
ORBITS["opc"] = ORBITS["opc"][:3] + (147 + OPC_DPHASE, -1)
PROBE_SPEED = 500.0
DEBRIS_KICK = {"barrel": 20.0, "muzzle": 40.0}     # 20 m/s × (j + 1)
GD_MU = 24.2 * 900.0                  # gravité de Léviathe : linéaire, 24,2 m/s² à 900 m
GD_WELL = 4000.0                      # rayon de sa zone de gravité (SphereCollider)
SUN_MU = 100.0 * 2000.0 ** 2          # Soleil : carré inverse, 100 m/s² à 2000 m
GD_HIDE = 850.0                       # disque opaque de Léviathe (nuages 950 m) moins un morceau
PROBE_LIFE = 180.0                    # balise de la sonde (NomaiProbe_BeaconLight)


def _look(f, up=np.array([0.0, 1, 0])):
    """Quaternion.LookRotation de Unity en matrice (colonnes : droite, haut, avant)."""
    f = f / np.linalg.norm(f); x = _cross3(up, f); x /= np.linalg.norm(x)
    return np.stack([x, _cross3(f, x), f], 1)


def _opc_rot(rng):
    """Rotation uniforme (quaternion unitaire tiré sur la sphère S3)."""
    q = rng.normal(size=4); w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _gd_at(T):
    th = math.radians(282) + TAU * T * K / 663.3
    return 16457.6 * np.array([math.cos(th), 0, math.sin(th)]), 16457.6 * TAU * K / 663.3 * np.array([-math.sin(th), 0, math.cos(th)])


def _opc_rel(T):
    """Lance-sondes autour de Léviathe (orbite rétrograde) : position et vitesse relatives."""
    w = TAU * K / 51.1
    th = math.radians(147 + OPC_DPHASE) - w * T
    r = 1200 * S_M
    return r * np.array([math.cos(th), 0, math.sin(th)]), r * w * np.array([math.sin(th), 0, -math.cos(th)])


def _hidden_by_gd(d):
    """Règle du jeu (OrbitalProbeLaunchController.FixedUpdate) : un morceau est échangé
    quand l'angle entre (morceau - Léviathe) et (Léviathe - Âtrebois) passe sous 20°,
    c.-à-d. derrière Léviathe vu d'Âtrebois ; ici la caméra tient le rôle d'Âtrebois."""
    cd = camera()[2]
    return d @ cd > np.linalg.norm(d) * math.cos(math.radians(20.0))


# Disques à ne pas traverser à l'écran (m : rayon du jeu + atmosphère/lueur)
DISKS = {"sunstation": 100, "ash": 250, "ember": 250, "th": 380, "attlerock": 100, "bh": 380,
         "lantern": 150, "gd": 1000, "db": 1000, "qm": 160, "comet": 250, "wh": 80}
SUN_DISK = 2600.0
PROBE_MARGIN = 100.0                  # demi-largeur de la balise et de la traînée (départ : 1145 m de Léviathe)
_DISK_TRACK = None


def _disk_track():
    """Positions des astres pendant la vie de la sonde (pas de 1 s), calculées une fois."""
    global _DISK_TRACK
    if _DISK_TRACK is None:
        ts = np.arange(OPC_LAUNCH, OPC_LAUNCH + PROBE_LIFE + 1.0, 1.0)
        names = list(DISKS)
        pos = np.array([[State(t).pos[k] for k in names] for t in ts])
        rad = np.array([DISKS[k] for k in names] + [SUN_DISK], float)
        pos = np.concatenate([pos, np.zeros((len(ts), 1, 3))], 1)      # Soleil au centre
        _DISK_TRACK = (ts, pos, rad)
    return _DISK_TRACK


def _probe_path(R, tip, p_rel, v_rel):
    """Trajectoire de la sonde : gravité de Léviathe (dans sa zone) et du Soleil."""
    L = OPC_LAUNCH
    pg, vg = _gd_at(L)
    x = pg + p_rel + R @ tip
    v = vg + v_rel + PROBE_SPEED * R[:, 2]
    n = int(round(PROBE_LIFE / 0.05))
    ts = L + 0.05 * np.arange(n + 1)
    xs = np.empty((n + 1, 3)); xs[0] = x
    for i in range(n):
        g = _gd_at(ts[i])[0]
        d = x - g; r = np.linalg.norm(d)
        a = -SUN_MU * x / np.linalg.norm(x) ** 3
        if r < GD_WELL: a = a - GD_MU * d / (r * r)
        v = v + a * 0.05; x = x + v * 0.05
        xs[i + 1] = x
    return ts, xs


def _crosses_disk(ts, xs):
    """La sonde (vue de la caméra, à l'écran) passe-t-elle sur le disque d'un astre ?"""
    cr, cu, cd = camera()
    tt, pos, rad = _disk_track()
    idx = np.searchsorted(ts, tt).clip(0, len(ts) - 1)
    pr = xs[idx]
    P = np.stack([pr @ cr, pr @ cu], -1)                       # sonde à l'écran (m)
    on = (np.abs(P[:, 0]) < HALFW + 2000) & (np.abs(P[:, 1]) < HALFW * 1440 / 5120 + 2000)
    a, b = P[:-1], P[1:]                                        # segments de 1 s
    C = np.stack([pos[:-1] @ cr, pos[:-1] @ cu], -1)            # (n, astres, 2)
    ab = (b - a)[:, None, :]
    u = (((C - a[:, None, :]) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9)).clip(0, 1)
    d = np.linalg.norm(a[:, None, :] + u[..., None] * ab - C, axis=-1)
    hit = (d < rad + PROBE_MARGIN) & (on[:-1] | on[1:])[:, None]
    # Léviathe : le canon tire de devant elle, la sonde peut passer devant son disque,
    # jamais derrière (cachée) ni dedans
    gi = list(DISKS).index("gd")
    zp = (xs[idx] @ cd)
    zs = zp[:-1] + u[:, gi] * (zp[1:] - zp[:-1])
    zg = pos[:-1, gi] @ cd
    front = zg - np.sqrt(np.maximum(rad[gi] ** 2 - d[:, gi] ** 2, 0.0))
    hit[:, gi] &= zs > front - PROBE_MARGIN
    return bool(hit.any())


def _behind_gd(d):
    """d = position - centre de Léviathe : caché derrière son disque, vu de la caméra ?"""
    cd = camera()[2]
    z = d @ cd
    return z > 0 and np.linalg.norm(d - z * cd) < GD_HIDE


def fake_vis(k, T):
    """Opacité d'un faux morceau (1, puis fondu s'il n'est jamais passé derrière Léviathe)."""
    f = OPC_SHOT.get("fade", {}).get(k)
    return 1.0 if f is None else float(np.clip(1 - (T - f) / FAKE_FADE, 0.0, 1.0))


def _opc_launch(loop=0):
    rng = np.random.default_rng([4242, loop])
    rel = BODY0.get("opc_launch", {})
    L = OPC_LAUNCH
    p_rel, v_rel = _opc_rel(L)
    tip = np.array(rel.get("probe", [0, 0, 49.59]))
    # Direction tirée au hasard, en écartant celles dont la trajectoire passerait sur
    # le disque d'un astre à l'écran (devant ou derrière : on croirait qu'elle le traverse)
    best = None
    for _ in range(200):
        R = _opc_rot(rng)
        path = _probe_path(R, tip, p_rel, v_rel)
        if not _crosses_disk(*path):
            break
        best = best or (R, path)
    else:
        R, path = best
    fwd = R[:, 2]
    out = {"R": R, "fwd": fwd, "rel": {}, "path": {}, "hide": {}, "show": {}, "tumble": {}}
    # Fausses pièces : RandomAngularVelocity (0,05–0,15 rad/s, axe au hasard) dès le
    # début de la boucle dans le jeu, 1 s avant le tir ; ici aussi 1 s avant le tir
    for k in ("barrel", "muzzle"):
        a = rng.normal(size=3)
        out["tumble"][k] = (float(rng.uniform(0.05, 0.15)), a / np.linalg.norm(a))
    if not rel:
        return out
    # Faux morceaux : partent du canon intact, puis seulement la gravité de Léviathe
    # (repère de Léviathe ; l'effet de marée du Soleil, ~1e-4 m/s², est négligé)
    dt = 0.1
    out["fade"] = {}
    for k in ("barrel", "muzzle"):
        M = np.array(rel[k])
        M[2, 3] -= OPC_GAP_FIX                 # tube recollé contre le corps (écart, voir OPC_GAP_FIX)
        out["rel"][k] = M
        x = p_rel + R @ M[:3, 3]
        v = v_rel + DEBRIS_KICK[k] * fwd
        ts, xs = [L], [x.copy()]
        t = L
        hide = None
        while t < CYCLE:
            r = np.linalg.norm(x)
            a = -GD_MU * x / (r * r) if r < GD_WELL else 0.0
            v = v + a * dt; x = x + v * dt; t += dt
            ts.append(t); xs.append(x.copy())
            # dans les nuages : retiré seulement une fois tout le morceau dessous
            if t > L + 2.0 and (_hidden_by_gd(x) or _behind_gd(x) or r < 950.0 - FAKE_RAD[k]):
                hide = t; break
            if t >= L + FAKE_MAX:              # jamais passé derrière : s'efface (écart)
                hide = t + FAKE_FADE; out["fade"][k] = t
                while t < hide:
                    r = np.linalg.norm(x)
                    a = -GD_MU * x / (r * r) if r < GD_WELL else 0.0
                    v = v + a * dt; x = x + v * dt; t += dt
                    ts.append(t); xs.append(x.copy())
                break
        out["path"][k] = (np.array(ts), np.array(xs))
        out["hide"][k] = hide if hide is not None else CYCLE
        # vrai débris allumé caché derrière Léviathe, une fois le faux retiré (pas
        # de double : la caméra fixe ne balaie pas le cône comme Âtrebois dans le jeu)
        a0 = {"barrel": 133.04, "muzzle": 122.78}[k] + OPC_DPHASE
        show = CYCLE
        t = out["hide"][k]
        while t < CYCLE:
            th = math.radians(a0) - TAU * t * K / 51.1
            q = 1200 * S_M * np.array([math.cos(th), 0, math.sin(th)])
            if _hidden_by_gd(q) or _behind_gd(q):
                show = t; break
            t += 0.1
        out["show"][k] = show
    out["probe"] = path
    return out


def _interp(path, T):
    ts, xs = path
    i = int(np.clip(np.searchsorted(ts, T) - 1, 0, len(ts) - 2))
    f = (T - ts[i]) / (ts[i + 1] - ts[i])
    return xs[i] + (xs[i + 1] - xs[i]) * min(max(f, 0.0), 1.0)


def probe(T):
    """Position et vitesse de la sonde (None avant le tir et après la vie de sa balise)."""
    if "probe" not in OPC_SHOT or not (OPC_LAUNCH <= T < OPC_LAUNCH + PROBE_LIFE):
        return None, None
    path = OPC_SHOT["probe"]
    p = _interp(path, T)
    return p, (_interp(path, T + 0.05) - p) / 0.05


COMET_K = 0.99                        # échelle de l'orbite de l'Intrus (écart, nico)


class State:
    """Tout ce qu'il faut pour dessiner l'instant T de la boucle."""

    def __init__(self, T):
        self.T = T
        Tm = T * K
        self.Tm = Tm

        # --- Soleil (valeurs du jeu, voir sun.py) ---
        import sun as _sun
        self.sun = sn = _sun.SunState(T)
        self.rs = sn.R
        self.grow = self.red = sn.p
        self.white = sn.ct
        self.tsn = T - 1330
        self.wall = sn.wall if sn.exploded else -1.0
        self.lc = sn.light_on(5000.0)
        self.li = 1.0

        # Sable (SandLevelController : diamètre de la sphère de sable, en minutes)
        mn = T / 60
        self.r_ash_sand = 0.5 * curve(SAND_ASH, mn) * S["tw"]
        self.r_emb_sand = 0.5 * curve(SAND_EMBER, mn) * S["tw"]
        # Colonne de sable (SandFunnelController : pousse à 2:00 et s'éteint à 20:09, en 10 s, SmoothStep)
        self.sand_on = smoothstep(120, 130, T) * (1 - smoothstep(1209, 1219, T))
        # Lanterne : le cœur de lave baisse (MoltenCore_VM)
        self.lava_scale = curve(LAVA, mn)
        self.lava = 100.6 * self.lava_scale / 1.15

        # --- Orbites (valeurs du jeu : InitialMotion + GravityVolume) ---
        # Le jeu lance chaque astre à la vitesse d'orbite circulaire autour de
        # son primaire ; sens = cross(r, haut) => angle croissant (+1),
        # _orbitAngle = 180 => rétrograde (-1).
        p, ang = {}, {}
        def circ(key, center, a, per, a0, direction):
            ang[key] = math.radians(a0) + direction * TAU * Tm / per
            p[key] = center + orbit(a, per, a0, direction, Tm)
        for key, (parent, a, per, a0, direction) in ORBITS.items():
            circ(key, p[parent] if parent else ZERO, a, per, a0, direction)
        # Morceaux du canon arrachés : même orbite que le lance-sondes, un peu devant
        circ("barrel", p["gd"], 1200 * S_M, 51.1, 133.04 + OPC_DPHASE, -1)
        circ("muzzle", p["gd"], 1200 * S_M, 51.1, 122.78 + OPC_DPHASE, -1)
        # Faux morceaux du canon (tube, bouche) : en place avant le tir, puis en vol libre
        # autour de Léviathe jusqu'à ce qu'ils passent derrière elle (voir _opc_launch)
        for k in ("barrel", "muzzle"):
            if T >= OPC_LAUNCH and k in OPC_SHOT["path"]:
                p["f" + k] = p["gd"] + _interp(OPC_SHOT["path"][k], Tm)
            else:
                p["f" + k] = p["opc"] + OPC_SHOT["R"] @ OPC_SHOT["rel"].get(k, np.eye(4))[:3, 3]
        self.probe_pos, self.probe_vel = probe(T)
        p["wh"] = np.array([-23000.0, 0, 0])
        p["stranger"], st_axis, self.stranger_vis, self.sail_t, self.stranger_alive = stranger(T)
        p["ring"] = p["stranger"]
        p["sat"] = satellite(T)
        p["ship"], ship_R, self.ship_flames, self.ship_grow, ship_att, ship_hid = ship(T)
        p["whs"] = np.array([-22538.0, 0, 0])
        # La Station solaire n'a pas d'heure de destruction : elle disparaît
        # quand le Soleil, en grossissant, l'atteint.
        # détruite quand le Soleil l'atteint (~741 s) ; reste détruite pendant
        # l'effondrement, où le rayon redescend (sinon elle réapparaissait à 1327 s)
        self.st_alive = self.rs < 2296 - 60 and T < 1320.0

        # --- L'Intrus : Kepler (lancé à l'aphélie à 0,425 × la vitesse circulaire, rétrograde) ---
        e, a, P = 0.8194, 13246.0, 478.95
        M = (math.pi + TAU * T / P) % TAU
        E = M + 0.85 * e * (1 if math.sin(M) >= 0 else -1)
        for _ in range(20):
            E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        b = math.sqrt(1 - e * e)
        # orbite réduite à 99 % (nico, 29/10) : à l'aphélie (24,1 km) elle sortait
        # du cadre ~1 min ; là, son centre ne sort plus que ~25 s
        p["comet"] = COMET_K * a * np.array([math.cos(E) - e, 0.0, -b * math.sin(E)])
        v = np.array([-math.sin(E), 0.0, -b * math.cos(E)])
        self.comet_vel = v / np.linalg.norm(v)
        self.comet_r = float(np.linalg.norm(p["comet"]))
        self.comet_alive = T < 1187 and self.comet_r > self.rs + 83 * S["il"]

        # --- Lune quantique (QuantumMoon.Collapse) ---
        p["qm"], qi = quantum_moon(T, p, self.rs)
        # près de l'Œil : cachée dans la vue d'ensemble ; qm_jump change à chaque saut ;
        # blink = ouverture des yeux (clignement pendant le saut, post.glsl)
        self.qm_visible = qi["visible"]
        self.qm_at_eye, self.qm_eye, self.qm_jump = qi["at_eye"], qi["eye"], qi["jump"]
        self.blink = qi["blink"]
        p["eye"] = EYE_POS
        self.pos = p

        # --- Orientation : celle de la scène du jeu, puis rotation propre ou alignement ---
        R = {}
        for k in self.SCALE_OF:
            R[k] = R0(k)
        for k, (w, axis) in SPIN.items():           # InitialMotion._initAngularSpeed (rad/s)
            R[k] = angle_axis(R0(k) @ axis, w * Tm) @ R0(k)
        # AlignWithTargetBody : un axe local reste pointé vers la cible ; en orbite
        # dans le plan, ça revient à tourner autour de Y du même angle que la cible.
        def aligned(k, target_pos, axis):
            d = target_pos - p[k]
            d0 = BODY0["target0"][k]
            base = from_to(R0(k) @ axis, d0) @ R0(k)
            dphi = math.atan2(d[2], d[0]) - math.atan2(d0[2], d0[0])
            return rot_y(-dphi) @ base
        for k, (w, axis) in TUMBLE.items():          # RandomAngularVelocity (axe du monde)
            R[k] = angle_axis(axis, w * Tm) @ R0(k)
        # Lance-sondes : orientation tirée au début de chaque boucle (_opc_rot, set_loop) ;
        # les faux morceaux gardent celle du canon intact (aucune rotation au tir)
        R["opc"] = OPC_SHOT["R"]
        for k in ("barrel", "muzzle"):
            R["f" + k] = OPC_SHOT["R"] @ OPC_SHOT["rel"].get(k, np.eye(4))[:3, :3]
            if k in OPC_SHOT.get("tumble", {}):
                w, ax = OPC_SHOT["tumble"][k]
                R["f" + k] = angle_axis(ax, w * max(T - (OPC_LAUNCH - 1.0), 0.0)) @ R["f" + k]
        R["sunstation"] = aligned("sunstation", ZERO, np.array([0.0, -1, 0]))
        # Jeu : axe -X vers le Soleil (AlignWithTargetBody). Écart demandé par nico
        # (29/10) : orientée selon sa trajectoire, nez (-X) dans le sens du mouvement.
        R["comet"] = aligned("comet", p["comet"] + self.comet_vel, np.array([-1.0, 0, 0]))
        R["attlerock"] = aligned("attlerock", p["th"], np.array([0.0, 0, -1]))
        # Axe Y local (rotation propre, départ) à l'opposé du Soleil (voir stranger_axis).
        # La coque extérieure (StaticRing) a le même axe mais ne tourne pas.
        Rs = from_to(R0("stranger") @ np.array([0.0, 1, 0]), st_axis)
        R["stranger"] = angle_axis(st_axis, -0.05 * T) @ Rs @ R0("stranger")
        R["ring"] = Rs @ R0("ring")
        # toujours tourné vers le Soleil (nico, 29/10) : axe de visée -Y local, comme
        # AlignWithTargetBody du jeu (qui, lui, vise Âtrebois)
        to_sun = -p["sat"] / np.linalg.norm(p["sat"])
        R["sat"] = angle_axis(to_sun, SAT_SWAY * math.sin(TAU * T / SAT_SWAY_PERIOD)) @ from_to(R0("sat") @ SAT_AXIS, to_sun) @ R0("sat")
        R["eye"] = EYE_ROT
        R["ship"] = ship_R
        if ship_att is not None and ship_att[0] in p and ship_att[0] in R:
            # posé / à côté d'un astre : vraie pose de l'astre (mode 1 : tourne avec lui)
            k, mode, lp, lr = ship_att
            if mode == 1:
                p["ship"], R["ship"] = p[k] + R[k] @ lp, R[k] @ lr
            else:
                p["ship"], R["ship"] = p[k] + lp, lr
        # visible (sur son pas de tir puis en vol) jusqu'au passage du mur de la supernova
        fade = 1.0
        for h, (a_, b_) in SHIP_FADE.items():
            if h in p:
                fade = min(fade, smoothstep(b_, a_, float(np.linalg.norm(p["ship"] - p[h]))))
        self.ship_fade = fade                    # 1 = net, 0 = fondu dans les nuages / le brouillard
        self.ship_alive = not ship_hid and fade > 0.004 and not (sn.exploded and sn.wall >= float(np.linalg.norm(p["ship"])))
        # près du satellite (devant la caméra) : dessiné avec sa perspective (render)
        cd_ = camera()[2]
        self.ship_satw = smoothstep(20000.0, 2500.0, float(np.linalg.norm(p["ship"] + cd_ * CAM_BACK)))
        self.rot = R
        self.scale = self.SCALE_OF
        self.models = {k: model(p[k], R[k], self.SCALE_OF[k]) for k in self.SCALE_OF}

    SCALE_OF = {"ash": S["tw"], "ember": S["tw"], "th": S["th"], "attlerock": S["th"], "bh": S["bh"],
                "lantern": S["bh"], "gd": S["gd"], "opc": S["opc"], "barrel": S["opc"], "muzzle": S["opc"],
                "fbarrel": S["opc"], "fmuzzle": S["opc"], "db": S["db"], "comet": S["il"],
                "qm": S["qm"], "wh": S["wh"], "whs": S["st"], "sunstation": S["st"],
                "stranger": 1.0, "ring": 1.0, "sat": 1.0, "eye": 1.0, "ship": 1.0}

    def visible(self, body):
        """Visible dans la vue d'ensemble. L'Œil (et la Lune près de lui) : jamais ici ;
        c'est la caméra qui les montre quand elle les a suivis (render.Renderer._visible)."""
        if body == "eye":
            return False
        if body == "sunstation":
            return self.st_alive
        if body == "comet":
            return self.comet_alive
        if body == "qm":
            return self.qm_visible
        if body in ("stranger", "ring"):
            return DLC and self.stranger_alive
        if body == "ship":
            return self.ship_alive
        if body in ("barrel", "muzzle"):          # vrais débris : allumés une fois cachés
            return self.T >= OPC_SHOT["show"].get(body, 0.0)
        if body in ("fbarrel", "fmuzzle"):
            return self.T < OPC_SHOT["hide"].get(body[1:], CYCLE)
        return True


def camera():
    """Repère de la caméra orthographique : droite, haut, direction de visée."""
    cd = np.array([0.0, -math.sin(ELEV), math.cos(ELEV)])
    cr = np.array([1.0, 0.0, 0.0])
    cu = np.array([0.0, math.cos(ELEV), math.sin(ELEV)])
    return cr, cu, cd


# --- Vaisseau hearthien (écart, demande de nico 08-09/11/2026) ---
# Vol simulé comme dans le jeu : poussée ShipThrusterModel (50 m/s² par axe local),
# rotation ≤ 2 rad/s², gravité = puits du jeu additionnés, pilote automatique du jeu
# (Autopilot.FlyToDestination : annule la dérive, pousse, contre-poussée). Flammes :
# ThrusterFlameController (ressort k = 100, c = 10) pour chacun des 10 propulseurs.
# Un itinéraire par type de boucle (SHIP_KINDS, boucle n -> type n % 5) :
#   0 grand tour : Lune d'Âtrebois (posé), lance-sondes (à côté), Cravité (posé au nord),
#     Léviathe (orbite), l'Inconnu (à côté), Lune quantique (posé), Sablière Noire
#     (posé), puis il plonge dans le brouillard de Sombronces (disparaît).
#   1 station solaire : tente de se poser sur la Station solaire, puis quelques astres.
#   2 l'Inconnu : va se placer près du satellite (vue perspective, à côté de lui) pour
#     regarder l'Inconnu se dévoiler, puis entre dans son hangar (côté lumière) et
#     part avec lui.
#   3 l'Intrus : se pose sur la comète et la chevauche au ras du Soleil, puis la station
#     du Trou blanc, la Sablière Rouge, et d'autres astres.
#   4 feu de camp : quelques astres puis retour sur son pas de tir pour la fin.
# Posé ou à côté d'un astre, le vaisseau est accroché à son repère (State le place
# avec la vraie pose de l'astre) ; les descentes sont tracées dans ce repère et les
# flammes en sont déduites (accélération moins gravité).
SHIP_LAUNCH = 40.0                    # allumage (s) : après le tir du lance-sondes
SHIP_IGNITION = 1.0                   # ShipThrusterController._ignitionDuration
SHIP_LIFT = 4.0                       # poussée vers le haut avant le pilote automatique (s)
SHIP_DT = 0.1                         # pas de la simulation (s)
SHIP_GRID = 0.5                       # pas du suivi des astres (State)
SHIP_THRUST = 50.0                    # _maxTranslationalThrust
SHIP_ROT = 2.0                        # _maxRotationalThrust (rad/s²)
SHIP_FEET = 3.8                       # pieds du train d'atterrissage sous l'origine de Ship_Body (m)
# Puits de gravité (GravityVolume + SphereCollider du jeu) :
# astre -> (g en surface, rayon de surface, carré inverse ?, rayon du puits). Le jeu les additionne.
SHIP_WELLS = {"sun": (100.0, 2000.0, True, 30000.0), "th": (12.0, 250.0, False, 4000.0),
              "attlerock": (5.0, 100.0, True, 1300.0), "focal": (8.0, 200.0, False, 3000.0),
              "bh": (10.0, 300.0, False, 4000.0), "lantern": (7.0, 130.0, False, 2000.0),
              "gd": (24.2, 900.0, False, 4000.0), "db": (5.0, 650.0, False, 2000.0),
              "qm": (5.0, 110.0, False, 1000.0), "comet": (5.0, 110.0, False, 4000.0)}
# distance d'arrivée du pilote automatique (m)
SHIP_ARR = {"th": 650, "attlerock": 320, "focal": 1000, "bh": 750, "gd": 2500, "db": 1800,
            "qm": 500, "comet": 450, "opc": 600, "sunstation": 600, "stranger": 1200,
            "satv": 500, "whs": 350, "ember": 500, "ash": 500}
# rayon de sécurité des traversées (m) ; Soleil : son rayon + marge
SHIP_AVOID = {"th": 450, "attlerock": 160, "ash": 300, "ember": 300, "bh": 560, "lantern": 240,
              "gd": 1000, "opc": 300, "db": 1150, "sunstation": 330, "qm": 220, "comet": 160,
              "stranger": 750}
SHIP_SUN_MARGIN = 400.0
# rayon réel (m) : sert à l'agrandissement (render.SHIP_SCALE, seulement loin des
# surfaces) et à « jamais sous la surface de la cible »
SHIP_SURF = {"th": 260, "attlerock": 100, "ash": 170, "ember": 170, "bh": 300, "lantern": 130,
             "gd": 950, "opc": 120, "db": 700, "sunstation": 230, "qm": 150, "comet": 100,
             "stranger": 520, "whs": 60}
SHIP_GROUND_MIN = {"attlerock": 60, "ash": 80, "ember": 110, "bh": 240, "comet": 60,
                   "sunstation": 100, "whs": 30, "th": 230}
# Station solaire : elle ne va que de y = -203 à +41 m (repère de la station) ; « vers le haut
# depuis le centre » tombait dans le vide (vaisseau posé à y = 234 m, 09/11). Seule zone
# assez plate pour le train : le toit à y = 34,47 m ; autour de (-80, -12), plat à < 1 cm sur 12 x 12 m.
SHIP_SUNSTATION_PAD = np.array([-80.0, 34.467, -12.0])
SHIP_GROUND_R = {"qm": 80.0}          # Lune quantique : sol sous les nuages (110 m), pas de maillage solide
# Couches de nuages / brouillard : (rayon où le vaisseau commence à s'y fondre, rayon où il a disparu)
SHIP_FADE = {"gd": (950.0, 885.0), "qm": (110.0, 92.0), "db": (790.0, 720.0)}
# Léviathe : sous les nuages (océan vers 500 m), le vaisseau plonge jusque-là puis remonte
SHIP_GD_TOP, SHIP_GD_LOW = 1180.0, 620.0
# Posé, en vue d'ensemble : agrandissement minimal = SHIP_LAND_K x rayon de l'astre (sinon ~1 pixel)
SHIP_LAND_K = 0.06


def sand_r(k, T):
    """Rayon de la sphère de sable du Sablier (ash) ou de Braise (ember) à l'instant T."""
    return 0.5 * curve(SAND_ASH if k == "ash" else SAND_EMBER, T / 60.0) * S["tw"]
# Ship_Body dans le repère d'Âtrebois (ShipContainer, pas de tir du village)
SHIP_PAD = np.array([[-0.9975, -0.0703, 0.0042, -16.45],
                     [0.02, -0.2251, 0.9741, -52.67],
                     [-0.0675, 0.9718, 0.226, 227.39]])
# Hangar de l'Inconnu (repère de la coque fixe StaticRing, axe Y) : couloir libre entre
# les bras des voiles (lancer de rayon), à 270 m de l'axe ; baie côté lumière vers y = -124 m
SHIP_HANGAR_R, SHIP_HANGAR_A = 270.0, math.radians(166.5)
# Près du satellite : point fixe devant la caméra (repère caméra), vu en perspective
SHIP_SAT_D, SHIP_SAT_NDC = 380.0, (0.64, -0.28)
# propulseurs (ordre fixe) -> direction locale de poussée qui les allume (ThrusterFlameController._thrusterFilter)
SHIP_THRUSTERS = [("ForwardLeftThrust", (0, 0, 1)), ("ForwardRightThrust", (0, 0, 1)),
                  ("BackwardLeftThrust", (0, 0, -1)), ("BackwardRightThrust", (0, 0, -1)),
                  ("UpLeftThrust", (0, 1, 0)), ("UpRightThrust", (0, 1, 0)),
                  ("DownLeftThrust", (0, -1, 0)), ("DownRightThrust", (0, -1, 0)),
                  ("RightThrust", (1, 0, 0)), ("LeftThrust", (-1, 0, 0))]
_SHIP_FILT = np.array([f for _, f in SHIP_THRUSTERS], float)
SHIP_KINDS = ("grand tour", "station solaire", "l'Inconnu", "l'Intrus", "feu de camp")
if not DLC:                                 # jeu de base : pas d'itinéraire vers l'Inconnu
    SHIP_KINDS = tuple(k for k in SHIP_KINDS if k != "l'Inconnu")
# visites au hasard (bouche-trous) : (cible, action)
SHIP_POOL = [("attlerock", "land"), ("focal", "orbit"), ("ember", "land"), ("ash", "land"),
             ("bh", "orbit"), ("gd", "orbit"), ("db", "orbit"), ("opc", "hover"), ("qm", "land"),
             ("th", "orbit"), ("bh", "land")]


def _ship_kind(loop):
    return SHIP_KINDS[loop % len(SHIP_KINDS)]


def _ship_steps(kind):
    """Étapes imposées du type de boucle ; ensuite (fill) des visites au hasard jusqu'à fill."""
    V = lambda go, do, stay=45.0, until=0.0, **kw: dict(go=go, do=do, stay=stay, until=until, **kw)
    if kind == "grand tour":
        steps = [V("attlerock", "land", 28), V("opc", "hover", 25, dist=260.0), V("bh", "land", 30, bias=(0, 1, 0)),
                 V("gd", "plunge", 12), V("stranger", "hover", 15, until=440.0, dist=1100.0), V("qm", "land", 40),
                 V("ash", "land", 60), V("db", "dive")]
        return [s for s in steps if DLC or s["go"] not in DLC_BODIES], None
    if kind == "station solaire":
        return [V("sunstation", "land", 15, bias=(0, 1, 0), intercept=True)], CYCLE
    if kind == "l'Inconnu":
        return [V("satv", "hover", 0.0, until=440.0), V("stranger", "enter")], None
    if kind == "l'Intrus":
        return [V("comet", "land", 0.0, until=300.0), V("whs", "land", 40, bias=(0, 1, 0)),
                V("ember", "land", 45)], CYCLE
    return [], 1080.0                       # feu de camp : visites, puis _ship_steps2


def _ortho(R):
    """Remet une matrice de rotation d'aplomb (avant puis haut)."""
    f = R[:, 2] / _nrm(R[:, 2])
    x = _cross3(R[:, 1], f); x /= _nrm(x)
    return np.stack([x, _cross3(f, x), f], 1)


def _look2(f, up):
    """_look qui tolère un « haut » presque parallèle à l'avant."""
    f = f / np.linalg.norm(f)
    if abs(float(f @ up)) > 0.995 * float(np.linalg.norm(up)):
        up = np.array([0.0, 0, 1]) if abs(f[2]) < 0.9 else np.array([1.0, 0, 0])
    return _look(f, up)


def _ship_pad(t):
    """Pose du vaisseau posé sur son pas de tir (Âtrebois tourne sur lui-même)."""
    w, axis = SPIN["th"]
    Rth = angle_axis(R0("th") @ axis, w * t * K) @ R0("th")
    return orbit_pos("th", t) + Rth @ SHIP_PAD[:, 3], Rth @ SHIP_PAD[:, :3]


def _sat_hover():
    """Point d'observation près du satellite (monde), relatif au satellite moyen."""
    cr, cu, cd = camera()
    t = math.tan(math.radians(SAT_FOV) / 2)
    D = SHIP_SAT_D
    eye = -cd * CAM_BACK
    return eye + cd * D + cr * (SHIP_SAT_NDC[0] * t * D) + cu * (SHIP_SAT_NDC[1] * t / SAT_ASPECT * D)


def _orbit_pva(k, ts):
    """Positions, vitesses, accélérations d'un astre de ORBITS sur la grille ts."""
    parent, a, per, a0, d = ORBITS[k]
    w = d * TAU * K / per
    th = math.radians(a0) + w * ts
    c, s = np.cos(th), np.sin(th)
    z = np.zeros_like(ts)
    P = a * np.stack([c, z, s], 1)
    V = a * w * np.stack([-s, z, c], 1)
    A = -w * w * P
    if parent:
        p2, v2, a2 = _orbit_pva(parent, ts)
        P, V, A = P + p2, V + v2, A + a2
    return P, V, A


def _rotvec(E):
    """Vecteur rotation (axe × angle) d'une matrice de rotation."""
    c = min(max((np.trace(E) - 1) / 2, -1.0), 1.0)
    a = math.acos(c)
    v = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])
    n = np.linalg.norm(v)
    if n < 1e-9:
        if a < 1e-3:
            return np.zeros(3)
        M = E + np.eye(3); i = int(np.argmax(np.diag(M)))
        ax = M[:, i] / np.linalg.norm(M[:, i])
        return ax * a
    return v / n * a


def _expm(r):
    """Rotation d'axe × angle r (Rodrigues)."""
    a = float(np.linalg.norm(r))
    if a < 1e-12:
        return np.eye(3)
    k = r / a
    Kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * Kx + (1 - math.cos(a)) * Kx @ Kx


import threading as _threading
_SHIP_TLS = _threading.local()            # fil du calcul : ship() renvoie le pas de tir (pas d'attente)
_SHIP_ATT_KEYS = ("th", "attlerock", "bh", "ash", "ember", "gd", "db", "opc", "qm", "comet",
                  "sunstation", "ring", "stranger", "sat", "whs", "focal")


def _ship_sim(loop=0):
    """Simule tout le vol d'une boucle. Renvoie les échantillons (voir ship())."""
    import sun as _sun
    import ground
    _SHIP_TLS.busy = True
    try:
        return _ship_sim2(loop, _sun, ground)
    finally:
        _SHIP_TLS.busy = False


def _ship_sim2(loop, _sun, ground):
    kind = _ship_kind(loop)
    rng = np.random.default_rng([2718, loop])
    dt = SHIP_DT
    t0 = SHIP_LAUNCH + SHIP_IGNITION
    ts = np.arange(t0, CYCLE + dt, dt)
    n = len(ts)
    # --- suivi des astres : State sur une grille (positions et rotations du jeu) ---
    tg = np.arange(t0 - 1.0, CYCLE + 2.0, SHIP_GRID)
    GP = {k: np.zeros((len(tg), 3)) for k in _SHIP_ATT_KEYS}
    GR = {k: np.zeros((len(tg), 3, 3)) for k in _SHIP_ATT_KEYS}
    for j, t in enumerate(tg):
        st = State(float(t))
        for k in _SHIP_ATT_KEYS:
            GP[k][j] = st.pos[k]
            GR[k][j] = st.rot.get(k, np.eye(3))
    BP, BV, BA = {}, {}, {}
    for k in set(SHIP_WELLS) - {"sun"} | set(SHIP_AVOID) | set(SHIP_SURF) | set(_SHIP_ATT_KEYS) | {"satv"}:
        if k in ORBITS:
            BP[k], BV[k], BA[k] = _orbit_pva(k, ts)
        elif k == "satv":
            continue
        else:
            g = GP[k]
            gv = np.gradient(g, SHIP_GRID, axis=0)
            ga = np.gradient(gv, SHIP_GRID, axis=0)
            if k == "qm":                       # sauts quantiques : pas d'accélération folle
                ga[:] = 0.0
            ip = lambda A: np.stack([np.interp(ts, tg, A[:, c]) for c in range(3)], 1)
            BP[k], BV[k], BA[k] = ip(g), ip(gv), ip(ga)
    hov = _sat_hover()
    sat_off = hov - GP["sat"].mean(0)
    BP["satv"], BV["satv"], BA["satv"] = BP["sat"] + sat_off, BV["sat"], BA["sat"]
    for D in (BP, BV, BA):
        D["sun"] = np.zeros((n, 3))
    sun_r = np.array([_sun.SunState(float(t)).R for t in ts[::10]])     # rayon du Soleil, chaque seconde
    wells = list(SHIP_WELLS.items())
    avoid = list(SHIP_AVOID.items())

    def Rk(k, i):
        """Rotation de l'astre k à l'échantillon i (grille interpolée)."""
        f = (ts[i] - tg[0]) / SHIP_GRID
        j = min(int(f), len(tg) - 2); u = f - j
        return _ortho((1 - u) * GR[k][j] + u * GR[k][j + 1])

    def grav(i, x):
        g = np.zeros(3)
        for k, (g0, r0, inv, rw) in wells:
            d = BP[k][i] - x
            r = float(_nrm(d))
            if 1e-6 < r < rw:
                g += (g0 * (r0 / r) ** 2 if inv else g0 * r0 / r) * d / r
        return g

    def host_g(k, r):
        if k not in SHIP_WELLS:
            return 0.0
        g0, r0, inv, _ = SHIP_WELLS[k]
        r = max(r, 1.0)
        return g0 * (r0 / r) ** 2 if inv else g0 * r0 / r

    why = {}

    def clear(i, x, skip=(), sun_m=SHIP_SUN_MARGIN):
        if float(_nrm(x)) < sun_r[min(i // 10, len(sun_r) - 1)] + sun_m:
            why[cur["ph"] + ">sun"] = why.get(cur["ph"] + ">sun", 0) + 1
            return False
        for k, r in avoid:
            if k not in skip and float(_nrm(BP[k][i] - x)) < r:
                why[cur["ph"] + ">" + k] = why.get(cur["ph"] + ">" + k, 0) + 1
                return False
        return True

    def nearest(i, x, skip=()):
        best, bd = None, 0.0
        ds = float(_nrm(x)) - sun_r[min(i // 10, len(sun_r) - 1)] - SHIP_SUN_MARGIN
        if ds < 300:
            best, bd = ZERO, ds
        for k, r in avoid:
            if k in skip:
                continue
            d = float(_nrm(BP[k][i] - x)) - r
            if d < 300 and (best is None or d < bd):
                best, bd = BP[k][i], d
        return best

    # --- échantillons ---
    X = np.zeros((n, 3)); Vv = np.zeros((n, 3)); RR = np.zeros((n, 3, 3)); FL = np.zeros((n, 10))
    ATT = np.full(n, -1, int); MODE = np.zeros(n, int); LP = np.zeros((n, 3)); LR = np.zeros((n, 3, 3))
    HID = np.zeros(n, bool)
    PH = [""] * n
    LOC = np.zeros((n, 3))
    KEYS = list(_SHIP_ATT_KEYS)
    cur = {"ph": "lift"}
    px, Rp = _ship_pad(t0)
    pm, _ = _ship_pad(t0 - 0.05)
    S = dict(x=px, v=(px - pm) / 0.05, R=Rp, w=np.zeros(3), fl=np.zeros(10), fv=np.zeros(10),
             att=None, lp=None, lr=None, landed=False, hid=False)

    def flames(loc):
        c = _SHIP_FILT @ loc               # jeu : un seul latéral à la fois (Right = +x, Left = -x)
        u = np.clip(c, 0.0, 1.0)
        u = u * u * (3 - 2 * u) * np.where(c >= SHIP_THRUST - 1, 1.0, 0.8)
        h = dt / 5
        for _ in range(5):
            S["fv"] = S["fv"] + (100.0 * (u - S["fl"]) - 10.0 * S["fv"]) * h
            S["fl"] = np.maximum(S["fl"] + S["fv"] * h, 0.0)

    def step(i, acc_world, Rt, g):
        """Un pas libre : poussée (repère monde) + gravité g, rotation vers Rt."""
        R = S["R"]
        loc = np.clip(R.T @ acc_world, -SHIP_THRUST, SHIP_THRUST)
        e = _rotvec(Rt @ R.T)
        th = float(_nrm(e))
        wd = e / th * min(math.sqrt(2 * SHIP_ROT * th) * 0.8, 3.0) if th > 1e-6 else np.zeros(3)
        al = (wd - S["w"]) / 0.3
        a = float(_nrm(al))
        if a > SHIP_ROT:
            al *= SHIP_ROT / a
        S["w"] = S["w"] + al * dt
        S["R"] = _ortho(_expm(S["w"] * dt) @ R)
        S["v"] = S["v"] + (R @ loc + g) * dt
        S["x"] = S["x"] + S["v"] * dt
        flames(loc)
        X[i], Vv[i], RR[i], FL[i] = S["x"], S["v"], S["R"], S["fl"]
        PH[i] = cur["ph"]; LOC[i] = loc; HID[i] = S["hid"]

    # --- accroché à un astre (posé, à côté, dedans) ---
    def attach(i, k, mode):
        """Passe du vol libre au repère de l'astre k (mode 1 : tourne avec lui, 2 : position seule).
        Renvoie la vitesse relative dans ce repère."""
        # position actuelle = échantillon i-1 ; vitesse relative mesurée dans le repère de
        # l'astre (tient compte de sa rotation : la Station solaire tourne en 35 s)
        j = max(i - 1, 1)
        loc = lambda m: (Rk(k, m) if mode == 1 else np.eye(3)).T @ (X[m] - BP[k][m])
        S["att"] = (k, mode)
        S["lp"] = loc(j)
        S["lr"] = (Rk(k, j) if mode == 1 else np.eye(3)).T @ RR[j]
        return (loc(j) - loc(j - 1)) / dt

    def kin_write(i, lp, lr, loc):
        k, mode = S["att"]
        Rb = Rk(k, i) if mode == 1 else np.eye(3)
        S["lp"], S["lr"] = lp, lr
        flames(loc)
        x = BP[k][i] + Rb @ lp
        X[i], RR[i], FL[i] = x, _ortho(Rb @ lr), S["fl"]
        ATT[i], MODE[i], LP[i], LR[i] = KEYS.index(k), mode, lp, lr
        PH[i] = cur["ph"]; LOC[i] = loc; HID[i] = S["hid"]

    def kin_go(i, pts, lr_t, v0=None, rot_time=5.0):
        """Trajet dans le repère de l'astre : points (cible, durée), arrêt à chacun
        (départ avec la vitesse v0 si donnée), rotation vers lr_t. Flammes = accélération
        moins gravité de l'astre, dans le repère du vaisseau."""
        k, mode = S["att"]
        seq = []
        a = S["lp"].copy()
        for m, (b, dur) in enumerate(pts):
            nn = max(1, int(round(dur / dt)))
            for j in range(1, nn + 1):
                u = j / nn
                if m == 0 and v0 is not None:
                    h10 = u ** 3 - 2 * u * u + u; h01 = -2 * u ** 3 + 3 * u * u
                    seq.append((1 - h01) * a + h10 * v0 * dur + h01 * b)
                else:
                    s_ = u * u * (3 - 2 * u)
                    seq.append(a + (b - a) * s_)
            a = b
        lr0 = S["lr"]
        e = _rotvec(lr_t @ lr0.T)
        nr = max(1, int(rot_time / dt))
        prev2, prev1 = S["lp"] - (v0 * dt if v0 is not None else 0), S["lp"]
        for j, lp in enumerate(seq):
            if i >= n:
                return i
            lr = _expm(e * smoothstep(0, 1, (j + 1) / nr)) @ lr0
            acc = (lp - 2 * prev1 + prev2) / (dt * dt)
            r = float(_nrm(lp))
            g = -host_g(k, r) * lp / r if r > 1e-6 else np.zeros(3)
            loc = np.clip(lr.T @ (acc - g), -SHIP_THRUST, SHIP_THRUST)
            kin_write(i, lp, lr, loc); i += 1
            prev2, prev1 = prev1, lp
        return i

    def kin_hold(i, until, landed):
        """Reste en place (posé : moteurs coupés ; en vol stationnaire : compense la gravité)."""
        k, mode = S["att"]
        lp, lr = S["lp"], S["lr"]
        r = float(_nrm(lp))
        g = -host_g(k, r) * lp / r if r > 1e-6 else np.zeros(3)
        loc = np.zeros(3) if landed else np.clip(lr.T @ (-g), -SHIP_THRUST, SHIP_THRUST)
        if landed and k in ("ash", "ember") and r > 1e-6:
            # le sable descend (Sablier) ou monte (Braise) : le vaisseau suit sa surface
            nup = lp / r
            rock = S.get("r_rock", 0.0)
            while i < n and ts[i] < until:
                q = nup * (max(rock, sand_r(k, ts[i])) + SHIP_FEET)
                kin_write(i, q, lr, loc); i += 1
            return i
        while i < n and ts[i] < until:
            kin_write(i, lp, lr, loc); i += 1
        return i

    def release(i):
        """Fin de l'accrochage : reprend le vol libre avec la vitesse du moment."""
        if S["att"] is None:
            return
        j = max(i - 1, 1)
        S["x"] = X[j].copy(); S["v"] = (X[j] - X[j - 1]) / dt
        S["R"] = RR[j].copy(); S["w"] = _rotvec(RR[j] @ RR[j - 1].T) / dt
        S["att"] = None; S["landed"] = False

    def takeoff(i):
        if S["att"] is None or S["hid"]:
            return i
        S["from"] = S["att"][0]
        if S["landed"]:
            k, _ = S["att"]
            nup = S["lp"] / max(float(_nrm(S["lp"])), 1e-6)
            cur["ph"] = "decollage:" + k
            i = kin_go(i, [(S["lp"] + nup * 90.0, 7.0)], S["lr"])
        release(i)
        return i

    # --- vol libre ---
    def fly(i, host, arr, sun_m=SHIP_SUN_MARGIN):
        """Pilote automatique vers host jusqu'à arr m, puis contre-poussée (vitesse relative nulle).
        Renvoie (indice d'arrivée, ok)."""
        phase = "fly"
        S["lat"] = False
        start = i
        launch = ts[start] < t0 + SHIP_LIFT + 1
        while i < n:
            x, v = S["x"], S["v"]
            d = BP[host][i] - x; dist = float(_nrm(d)); dn = d / max(dist, 1e-6)
            rel = BV[host][i] - v
            g = grav(i, x)
            grel = g - BA[host][i]
            near = dist < arr * 1.6
            skip = ((host, "opc", "ring", "stranger") if near else ()) + (("th",) if launch and i - start < 150 else ())
            org = S.get("from")                  # astre qu'on vient de quitter : ignoré tant qu'on s'en éloigne
            if org in SHIP_AVOID and i - start < 400 and float(_nrm(BP[org][i] - x)) < SHIP_AVOID[org] * 1.5:
                skip = skip + (("ash", "ember") if org in ("ash", "ember") else (org,))   # jumelles : 500 m l'une de l'autre
            if host == "opc" and near:            # le lance-sondes tourne à 1200 m de Léviathe (nuages 950 m)
                skip = skip + ("gd",)
                if float(_nrm(BP["gd"][i] - x)) < 1000.0:
                    why["gd<1000"] = why.get("gd<1000", 0) + 1
                    return i, False
            cur["ph"] = phase + ":" + host
            if _SHIP_DBG is not None:
                _SHIP_DBG.append((round(float(ts[i]), 1), phase, host, round(float(_nrm(x))), round(float(sun_r[min(i // 10, len(sun_r) - 1)])), round(dist), round(float(_nrm(rel)))))
            if not clear(i, x, skip, sun_m):
                return i, False
            if host in SHIP_SURF and dist < SHIP_SURF[host] + 80:
                why["surf"] = why.get("surf", 0) + 1
                return i, False
            cur["ph"] = phase + ":" + host
            if phase == "fly":
                v3 = dn * (rel @ dn)
                closing = float(_nrm(v3)) * -np.sign(d @ v3)
                cap = 0.85 * max(SHIP_THRUST - max(float(grel @ dn), 0.0), 10.0)
                if closing > 0 and closing * closing / (2 * cap) > dist - arr:
                    phase = "brake"
                else:
                    v4 = rel - v3
                    if closing < -1:
                        want = rel
                    elif float(_nrm(v4)) > (1.0 if S.get("lat") else SHIP_THRUST / 10):
                        S["lat"] = True
                        want = v4 + (0 if closing > 10 else v3)
                    elif closing > 0:
                        # le jeu : normalize(v4 × |v3|/2 − v3) ; à 50 Hz ça alterne d'un pas à
                        # l'autre et revient, en moyenne, à annuler juste la dérive et pousser le reste
                        S["lat"] = False
                        lat = v4 / dt
                        ln = float(_nrm(lat))
                        if ln > SHIP_THRUST:
                            lat *= SHIP_THRUST / ln; ln = SHIP_THRUST
                        fw = -v3 / max(float(_nrm(v3)), 1e-9)
                        want = lat + fw * math.sqrt(SHIP_THRUST ** 2 - ln * ln)
                    else:
                        S["lat"] = False
                        want = d
                    nw = float(_nrm(want))
                    mag = min(SHIP_THRUST, nw / dt) if S["lat"] else SHIP_THRUST
                    acc = mag * (want / nw if nw > 1e-9 else dn)
                    step(i, acc, _look2(dn, np.array([0.0, 1, 0])), g); i += 1
                    continue
            dv = rel
            m = float(_nrm(dv))
            if m < 0.3:
                if dist < SHIP_AVOID.get(host, 0) + 50 and host not in ("opc", "stranger"):
                    why["arr"] = why.get("arr", 0) + 1
                    return i, False
                if dist > arr * 1.4:                  # arrêté trop loin : on se rapproche encore
                    phase = "fly"; continue
                return i, True
            acc = dv / m * min(SHIP_THRUST, m / dt) - grel * (m < SHIP_THRUST * dt)
            step(i, acc, _look2(dn, np.array([0.0, 1, 0])), g); i += 1
            if i >= n:
                return i, False
            if host == "qm" and i > start and float(_nrm(BP["qm"][i] - BP["qm"][i - 1])) > 200.0:
                why["saut"] = why.get("saut", 0) + 1          # la lune a sauté : on recommence
                return i, False
            if i - start > 3000:
                why["long"] = why.get("long", 0) + 1
                return i, False
        return i, True

    def intercept(i, k, off=450.0):
        """Rendez-vous calculé (Station solaire : trop rapide pour le pilote automatique) :
        courbe de Hermite qui arrive au-dessus de la station (côté opposé au Soleil) avec
        sa vitesse ; on garde la durée qui demande le moins de poussée sans frôler le Soleil.
        Les flammes suivent la poussée nécessaire (accélération moins gravité)."""
        x0, v0 = S["x"].copy(), S["v"].copy()
        best = None
        for D in np.arange(30.0, 170.0, 5.0):
            j1 = i + int(D / dt)
            if j1 >= n:
                break
            pk, vk = BP[k][j1], BV[k][j1]
            out = pk / _nrm(pk)
            w = _cross3(pk, vk) / float(pk @ pk)          # rotation de l'orbite autour du Soleil
            p1 = pk + out * off
            v1 = vk + _cross3(w, out * off)
            us = np.linspace(0, 1, int(D / dt) + 1)[1:]
            h00, h10, h01, h11 = 2*us**3 - 3*us**2 + 1, us**3 - 2*us**2 + us, -2*us**3 + 3*us**2, us**3 - us**2
            P = np.outer(h00, x0) + np.outer(h10 * D, v0) + np.outer(h01, p1) + np.outer(h11 * D, v1)
            js = i + np.arange(len(us))
            r = np.sqrt((P ** 2).sum(1))
            if (r < sun_r[np.minimum(js // 10, len(sun_r) - 1)] + 150.0).any():
                continue
            if any((np.sqrt(((BP[a][js] - P) ** 2).sum(1)) < rr).any() for a, rr in avoid if a not in (k, "th")):
                continue
            A = np.gradient(np.gradient(P, dt, axis=0), dt, axis=0)
            G = -SUN_MU * P / r[:, None] ** 3
            peak = float(np.sqrt(((A - G) ** 2).sum(1)).max())
            if best is None or peak < best[0]:
                best = (peak, P, js)
        if best is None:
            why["intercept"] = why.get("intercept", 0) + 1
            return i, False
        _, P, js = best
        Vh = np.gradient(P, dt, axis=0)
        Ah = np.gradient(Vh, dt, axis=0)
        cur["ph"] = "interception:" + k
        for m, j in enumerate(js):
            g = grav(j, P[m])
            d = BP[k][j] - P[m]
            step(j, Ah[m] - g, _look2(d / _nrm(d), np.array([0.0, 1, 0])), g)
            S["x"], S["v"] = P[m].copy(), Vh[m].copy()
            X[j], Vv[j] = S["x"], S["v"]
        return js[-1] + 1, True

    def orbit(i, host, until, flee=False):
        """Mise en orbite (si besoin) puis orbite libre autour de host, nez vers l'avant.
        Petite correction si elle s'écarte du cercle ; un astre approche : on repart
        (flee : on s'écarte à pleine poussée)."""
        r0, burn = None, False
        cur["ph"] = "orbit:" + host
        while i < n and ts[i] < until:
            x, v = S["x"], S["v"]
            d = BP[host][i] - x
            r = float(_nrm(d)); dn = d / r
            pro = v - BV[host][i]
            gh = host_g(host, r)
            ob = nearest(i, x, (host, "opc") if host == "gd" else (host,))
            if ob is not None:
                if not flee:
                    return i
                away = x - ob; away /= _nrm(away)
                step(i, SHIP_THRUST * away, _look2(away, -d), BA[host][i] + gh * dn); i += 1
                r0 = None
                continue
            if r0 is None:
                r0 = max(r, SHIP_AVOID.get(host, 0) + 80.0)
                if float(_nrm(pro - dn * float(pro @ dn))) < 1.0:       # à l'arrêt : sens d'orbite au hasard
                    up = -dn
                    tang = _cross3(np.array([0.0, 1, 0]), up); tang /= _nrm(tang)
                    pro = angle_axis(up, float(rng.uniform(-0.45, 0.45))) @ tang * (1 if rng.random() < 0.5 else -1)
            tang = pro - dn * float(pro @ dn); tang /= max(float(_nrm(tang)), 1e-9)
            vd = tang * math.sqrt(gh * r) + dn * float(np.clip((r - r0) * 0.05, -6, 6))
            err = vd - (v - BV[host][i])
            e = float(_nrm(err))
            burn = e > 0.4 if burn else e > 3.0
            acc = err / e * min(SHIP_THRUST, e / dt) if burn else np.zeros(3)
            step(i, acc, _look2(tang, -d), BA[host][i] + gh * dn); i += 1
        return i

    def drift(i, until):
        """Attente en vol : le pilote garde sa position par rapport à l'astre le plus proche
        (compense la gravité, annule la vitesse relative) et s'écarte du Soleil s'il est trop près."""
        cur["ph"] = "attente"
        while i < n and ts[i] < until:
            x = S["x"]; g = grav(i, x)
            k = min(BP, key=lambda q: float(_nrm(BP[q][i] - x)) if q in BV and q not in ("sunstation", "sat", "satv") else 1e18)
            vref = BV[k][i] if k is not None and float(_nrm(BP[k][i] - x)) < 6000.0 else np.zeros(3)
            acc = -g + (vref - S["v"]) * 0.6
            r = float(_nrm(x)); rs = sun_r[min(i // 10, len(sun_r) - 1)]
            if r < rs + 3000.0:                    # trop près du Soleil : on s'en éloigne
                acc = acc + x / max(r, 1.0) * SHIP_THRUST
            step(i, acc, S["R"], g); i += 1
        return i

    # --- actions à l'arrivée ---
    def land(i, k, stay, until, bias=None, td=None, lr_land=None, up=None):
        v0 = attach(i, k, 1)
        lp0 = S["lp"]
        cur["ph"] = "approche:" + k
        if td is None:
            d0 = lp0 / _nrm(lp0)
            if bias is not None:
                d0 = d0 * 0.35 + np.array(bias, float); d0 /= _nrm(d0)
            best = None
            for tr in range(10):                   # un sol pas trop creux (pas au fond d'un cratère)
                dd = d0 if tr == 0 else d0 + rng.normal(size=3) * 0.25 * tr ** 0.5
                dd = dd / _nrm(dd)
                if k in SHIP_GROUND_R:
                    gp = dd * SHIP_GROUND_R[k]
                else:
                    gp = ground.surface(k, dd, max(float(_nrm(lp0)), 3 * SHIP_SURF.get(k, 300)))
                if gp is not None and float(_nrm(gp)) >= SHIP_GROUND_MIN.get(k, 0.0):
                    best = (gp, dd); break
            if best is None:
                best = (d0 * SHIP_SURF.get(k, 100), d0)
            gp, nup = best
            if k in ("ash", "ember"):              # sable plus haut que la roche : on se pose dessus
                S["r_rock"] = float(_nrm(gp)) if gp is not None else 0.0
                rs = sand_r(k, ts[min(i, n - 1)] + 40.0)
                if rs > float(_nrm(gp)):
                    gp = nup * rs
            td = gp + nup * SHIP_FEET
        else:
            nup = np.asarray(up, float) if up is not None else td / _nrm(td)
        if lr_land is None:
            f = S["lr"][:, 2] - nup * float(S["lr"][:, 2] @ nup)
            if _nrm(f) < 1e-3:
                f = _cross3(nup, np.array([1.0, 0, 0]))
            lr_land = _look2(f / _nrm(f), nup)
        # comme un pilote : arrêt au-dessus du site, descente, puis derniers mètres au ralenti
        H = td + nup * 90.0
        T1 = float(np.clip(_nrm(H - lp0) / 35.0, 6.0, 40.0))
        i = kin_go(i, [(H, T1), (td + nup * 10.0, 10.0), (td, 6.0)], lr_land, v0=v0)
        S["landed"] = True
        cur["ph"] = "pose:" + k
        return kin_hold(i, max(ts[min(i, n - 1)] + stay, until), True)

    def hover(i, k, stay, until, dist=None):
        if k == "satv":
            v0 = attach(i, "sat", 2)
            tgt = sat_off.copy()
            cr, cu, cd = camera()
            lr_t = _look2(cd, cu)                  # regarde le système, comme le satellite
        else:
            v0 = attach(i, k, 2)
            dirn = S["lp"] / _nrm(S["lp"])
            if k == "opc":
                out = BP["opc"][i] - BP["gd"][i]; out /= _nrm(out)
                dirn = dirn * 0.5 + out; dirn /= _nrm(dirn)
            tgt = dirn * dist
            lr_t = _look2(-dirn, np.array([0.0, 1, 0]))
        cur["ph"] = "a_cote:" + k
        T1 = float(np.clip(_nrm(tgt - S["lp"]) / 30.0, 6.0, 40.0))
        i = kin_go(i, [(tgt, T1)], lr_t, v0=v0)
        return kin_hold(i, max(ts[min(i, n - 1)] + stay, until), False)

    def enter_stranger(i):
        """Entre dans le hangar de l'Inconnu par le couloir libre de la coque fixe, côté lumière."""
        v0 = attach(i, "ring", 1)
        lp = S["lp"]
        c = np.array([math.cos(SHIP_HANGAR_A), 0.0, -math.sin(SHIP_HANGAR_A)])
        rad = np.array([lp[0], 0.0, lp[2]]); rr = float(_nrm(rad))
        rad = rad / rr if rr > 1 else c
        pts = []
        if lp[1] > -700:                          # on fait le tour par l'extérieur
            pts.append((rad * max(rr, 950.0) + np.array([0, lp[1], 0]), 10.0))
            pts.append((rad * max(rr, 950.0) + np.array([0, -900.0, 0]), 14.0))
        pts.append((c * SHIP_HANGAR_R + np.array([0, -900.0, 0]), 14.0))
        pts.append((c * SHIP_HANGAR_R + np.array([0, -176.0, 0]), 18.0))
        pts.append((c * (SHIP_HANGAR_R + 15.0) + np.array([0, -124.0, 0]), 8.0))
        lr_t = _look2(np.array([0.0, 1, 0]), -c)      # nez vers l'intérieur, ventre vers la coque
        cur["ph"] = "hangar"
        i = kin_go(i, pts, lr_t, v0=v0, rot_time=8.0)
        S["landed"] = True; S["hid"] = True       # à l'intérieur : caché par la coque
        return kin_hold(i, CYCLE + 1, True)

    def dive_db(i):
        """Plonge dans le brouillard de Sombronces (on ne le revoit plus)."""
        v0 = attach(i, "db", 2)
        dirn = S["lp"] / _nrm(S["lp"])
        cur["ph"] = "sombronces"
        lr_t = _look2(-dirn, np.array([0.0, 1, 0]))
        i0 = i
        i = kin_go(i, [(dirn * 1000.0, 12.0), (dirn * 450.0, 14.0)], lr_t, v0=v0)
        for j in range(i0, i):
            if _nrm(LP[j]) < 720.0:
                HID[j] = True
        S["hid"] = True
        return kin_hold(i, CYCLE + 1, False)

    def plunge(i, k, stay):
        """Léviathe : descend à la verticale dans la couche de nuages (on l'y voit disparaître),
        reste dessous (océan) puis remonte et ressort des nuages."""
        v0 = attach(i, k, 1)
        dirn = S["lp"] / _nrm(S["lp"])
        f = S["lr"][:, 2] - dirn * float(S["lr"][:, 2] @ dirn)
        if _nrm(f) < 1e-3:
            f = _cross3(dirn, np.array([1.0, 0, 0]))
        lr_t = _look2(f / _nrm(f), dirn)          # à plat, ventre vers les nuages
        cur["ph"] = "approche:" + k
        top = dirn * SHIP_GD_TOP
        T1 = float(np.clip(_nrm(top - S["lp"]) / 35.0, 6.0, 40.0))
        i = kin_go(i, [(top, T1)], lr_t, v0=v0)
        cur["ph"] = "plongee:" + k
        i0 = i
        i = kin_go(i, [(dirn * 960.0, 9.0), (dirn * SHIP_GD_LOW, 16.0)], lr_t)
        i = kin_hold(i, ts[min(i, n - 1)] + stay, False)
        cur["ph"] = "remontee:" + k
        i = kin_go(i, [(dirn * 960.0, 16.0), (top, 9.0)], lr_t)
        for j in range(i0, min(i, n)):
            if _nrm(LP[j]) < SHIP_FADE[k][1]:
                HID[j] = True
        return i

    def do(i, s):
        k, act = s["go"], s["do"]
        if act == "land" and k == "sunstation":     # toit plat de la station (pas le vide au-dessus)
            return land(i, k, s["stay"], s["until"], td=SHIP_SUNSTATION_PAD + np.array([0.0, SHIP_FEET, 0.0]),
                        up=np.array([0.0, 1.0, 0.0]))
        if act == "land":
            return land(i, k, s["stay"], s["until"], s.get("bias"))
        if act == "pad":
            return land(i, "th", s["stay"], s["until"], td=SHIP_PAD[:, 3].copy(), lr_land=SHIP_PAD[:, :3].copy())
        if act == "hover":
            return hover(i, k, s["stay"], s["until"], s.get("dist"))
        if act == "enter":
            return enter_stranger(i)
        if act == "dive":
            return dive_db(i)
        if act == "plunge":
            return plunge(i, k, s["stay"])
        release(i)
        return orbit(i, k, max(ts[min(i, n - 1)] + s["stay"], s["until"]))

    def go(i, s, tries=6):
        """Décolle si besoin, vole vers la cible, puis fait l'action. Renvoie (i, ok)."""
        k = s["go"]
        if k == "qm":                                # près de l'Œil : on attend son retour
            for _ in range(60):
                j1 = min(i + 600, n - 1)
                if i >= n or (float(_nrm(BP["qm"][i])) < 30000 and float(_nrm(BP["qm"][j1])) < 30000):
                    break
                i = kin_hold(i, ts[i] + 15.0, S["landed"]) if S["att"] is not None else drift(i, ts[i] + 15.0)
        tgt = "th" if s["do"] == "pad" else k
        arr = SHIP_ARR.get(tgt, 600)
        for _ in range(tries):
            i = takeoff(i)
            if i >= n:
                return i, False
            snap = (i, {kk: (vv.copy() if isinstance(vv, np.ndarray) else vv) for kk, vv in S.items()})
            before = dict(why)
            if s.get("intercept"):
                j, ok = intercept(i, tgt)
            else:
                j, ok = fly(i, tgt, arr, s.get("sun", SHIP_SUN_MARGIN))
            if ok and j < n:
                return do(j, s), True
            if j >= n:
                return j, False
            i = snap[0]; S.update({kk: (vv.copy() if isinstance(vv, np.ndarray) else vv) for kk, vv in snap[1].items()})
            hit = [kk.split(">")[1] for kk in why if ">" in kk and why[kk] > before.get(kk, 0)]
            if hit and not s.get("intercept") and S["att"] is None:
                # obstacle sur la route (Soleil, astre) : détour par un point à l'écart, au-dessus du plan
                ob = hit[0]
                a_, b_ = S["x"], BP[tgt][min(i + 300, n - 1)]
                o = ZERO if ob == "sun" else BP[ob][i]
                ro = float(sun_r.max()) + 2500.0 if ob == "sun" else SHIP_AVOID.get(ob, 500) + 1500.0
                dl = (b_ - a_) / max(float(_nrm(b_ - a_)), 1e-6)
                side = (a_ - o) - dl * float((a_ - o) @ dl)
                if float(_nrm(side)) < 1.0:
                    side = _cross3(np.array([0.0, 1, 0]), dl)
                side /= float(_nrm(side))
                wp = o + side * ro + np.array([0.0, 0.5 * ro, 0])
                BP["wp"], BV["wp"], BA["wp"] = np.tile(wp, (n, 1)), np.zeros((n, 3)), np.zeros((n, 3))
                cur["ph"] = "detour"
                j, ok = fly(i, "wp", 400.0)
                if ok and j < n:
                    i = j
                    continue
                i = snap[0]; S.update({kk: (vv.copy() if isinstance(vv, np.ndarray) else vv) for kk, vv in snap[1].items()})
            # on attend un meilleur alignement
            wait = ts[i] + 15.0
            if S["att"] is not None:
                i = kin_hold(i, wait, S["landed"])
            elif S.get("host") in SHIP_WELLS and float(_nrm(BP[S["host"]][i] - S["x"])) < 2.5 * SHIP_ARR.get(S["host"], 1000):
                i = orbit(i, S["host"], wait, True)
            else:
                i = drift(i, wait)
        return i, False

    # --- 1. décollage : propulseurs du dessous, assiette du pas de tir ---
    i = 0
    while i < n and ts[i] < t0 + SHIP_LIFT:
        _, Rt = _ship_pad(ts[i])
        step(i, S["R"] @ np.array([0.0, SHIP_THRUST, 0.0]), Rt, grav(i, S["x"])); i += 1
    S["host"] = "th"
    # --- 2. étapes imposées, puis visites au hasard ---
    steps, fill = _ship_steps(kind)
    for s in steps:
        if i >= n or S["hid"]:
            break
        i, ok = go(i, s, tries=14)
        if ok:
            S["host"] = s["go"] if s["go"] in SHIP_WELLS else None
    last = steps[-1]["go"] if steps else "th"
    limit = fill if fill is not None else -1.0
    while i < n and not S["hid"] and ts[i] < limit:
        cands = [c for c in SHIP_POOL if c[0] != last]
        k, act = cands[int(rng.integers(len(cands)))]
        s = dict(go=k, do=act, stay=float(rng.uniform(40, 75)), until=0.0, dist=260.0)
        i, ok = go(i, s, tries=2)
        if ok:
            last = k
            S["host"] = k if k in SHIP_WELLS else None
    if kind == "feu de camp" and i < n and not S["hid"]:
        i, ok = go(i, dict(go="th", do="pad", stay=0.0, until=CYCLE + 1))
    if i < n:                                     # reste du temps : là où il est
        if S["att"] is not None:
            i = kin_hold(i, CYCLE + 1, S["landed"])
        else:
            i = drift(i, CYCLE + 1)
    # vitesses des passages accrochés (pour l'interpolation)
    att = ATT >= 0
    dX = np.gradient(X, dt, axis=0)
    Vv[att] = dX[att]
    # agrandissement permis : rayon agrandi (10 m × k) ≤ un quart de la distance à la surface
    gap = np.full(n, 1e9)
    for k, r in SHIP_SURF.items():
        gap = np.minimum(gap, np.sqrt(((BP[k] - X) ** 2).sum(1)) - r)
    grow = np.clip(1.0 + (gap - 30.0) / 40.0, 1.0, 1e9)
    # posé ou au ras du sol : assez grand pour être vu en vue d'ensemble (agrandi autour des
    # pieds par render, il reste sur le sol) ; proportionné à l'astre
    near = np.full(n, 1e9); floor = np.ones(n)
    for k, r in SHIP_SURF.items():
        d = np.sqrt(((BP[k] - X) ** 2).sum(1)) - r
        m = d < near
        near[m] = d[m]; floor[m] = max(1.0, SHIP_LAND_K * r)
    grow = np.maximum(grow, floor)
    return dict(t0=t0, dt=dt, X=X, V=Vv, R=RR, F=FL, grow=grow, phase=PH, why=why, loc=LOC,
                att=ATT, mode=MODE, lp=LP, lr=LR, hid=HID, keys=KEYS, kind=kind)


def _ship_load(loop):
    global SHIP_SIM
    try:
        r = _ship_sim(loop)
    except Exception as e:                    # jamais d'arrêt du fond : il reste sur son pas de tir
        import traceback
        print("vaisseau : calcul impossible :", e, flush=True); traceback.print_exc()
        return
    if loop == _SHIP_LOOP:                    # (une boucle plus récente a pu être demandée entre-temps)
        SHIP_SIM = r


def _ship_start(loop):
    """Calcule le vol de la boucle à part (~3 s) ; en attendant, il est sur son pas de tir."""
    global SHIP_SIM, _SHIP_LOOP, _SHIP_THREAD
    SHIP_SIM, _SHIP_LOOP = None, loop
    _SHIP_THREAD = _threading.Thread(target=_ship_load, args=(loop,), daemon=True)
    _SHIP_THREAD.start()


def ship(T):
    """(position, orientation, flammes des 10 propulseurs, agrandissement permis,
    accrochage (astre, mode, pos. locale, rot. locale) ou None, caché ?) à l'instant T."""
    if getattr(_SHIP_TLS, "busy", False):
        p, R = _ship_pad(T)
        return p, R, np.zeros(10), 1.0, None, False
    if SHIP_SIM is None:
        if _SHIP_THREAD is None:
            _ship_start(_SHIP_LOOP)
        if T >= SHIP_LAUNCH + SHIP_IGNITION:   # déjà en vol (démarrage en cours de boucle, essais) : on attend
            _SHIP_THREAD.join()
    sm = SHIP_SIM
    if sm is None or T < sm["t0"]:
        p, R = _ship_pad(T)
        return p, R, np.zeros(10), max(1.0, SHIP_LAND_K * SHIP_SURF["th"]), None, False
    f = (T - sm["t0"]) / sm["dt"]
    i = min(int(f), len(sm["X"]) - 2); u = min(max(f - i, 0.0), 1.0)
    dt = sm["dt"]
    p0, p1, v0, v1 = sm["X"][i], sm["X"][i + 1], sm["V"][i] * dt, sm["V"][i + 1] * dt
    h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
    p = h00 * p0 + h10 * v0 + h01 * p1 + h11 * v1
    R = _ortho((1 - u) * sm["R"][i] + u * sm["R"][i + 1])
    fl = (1 - u) * sm["F"][i] + u * sm["F"][i + 1]
    g = (1 - u) * sm["grow"][i] + u * sm["grow"][i + 1]
    att = None
    a0, a1 = sm["att"][i], sm["att"][i + 1]
    if a0 >= 0 and a0 == a1 and sm["mode"][i] == sm["mode"][i + 1]:
        lp = (1 - u) * sm["lp"][i] + u * sm["lp"][i + 1]
        lr = _ortho((1 - u) * sm["lr"][i] + u * sm["lr"][i + 1])
        att = (sm["keys"][a0], int(sm["mode"][i]), lp, lr)
    hid = bool(sm["hid"][i] if u < 0.5 else sm["hid"][i + 1])
    return p, R, fl, float(g), att, hid


SHIP_SIM, _SHIP_LOOP, _SHIP_THREAD = None, 0, None
_SHIP_DBG = None                      # (réservé aux essais)


OPC_SHOT = {"R": np.eye(3), "fwd": np.array([0, 0, 1.0]), "rel": {}, "path": {}, "hide": {}, "show": {}}
OPC_SHOT = _opc_launch(0)             # (State, utilisé par _disk_track, lit OPC_SHOT)
OPC_LOOP = 0


def set_loop(n):
    """Nouvelle boucle n (temps absolu // CYCLE) : nouvelle orientation du canon."""
    global OPC_SHOT, OPC_LOOP, SHIP_SIM
    global QM_MANUAL, QM_MANUAL_LOOP
    if n != OPC_LOOP:
        OPC_SHOT, OPC_LOOP = _opc_launch(n), n
        _ship_start(n)                            # nouvel itinéraire du vaisseau
    if QM_MANUAL_LOOP is not None and n != QM_MANUAL_LOOP:   # nouvelle boucle : plus de sauts manuels
        QM_MANUAL, QM_MANUAL_LOOP = [], None
