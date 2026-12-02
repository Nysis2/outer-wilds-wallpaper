"""Caméra du fond : vue d'ensemble (orthographique, celle d'origine) ou zoom sur un astre.

Un clic sur un astre lance un zoom de ZOOM_TIME s : la caméra passe en perspective,
se cale sur l'astre et tourne lentement autour de lui, presque dans le plan des
orbites, pour voir les autres astres passer derrière. Un clic ailleurs (ou sur le
même astre) ramène à la vue d'ensemble ; un clic sur un autre astre y va directement.

La Lune quantique est suivie à chaque saut (vers une autre planète ou vers l'Œil de
l'univers, voir sim.EYE_POS) : la caméra la rejoint par un voyage, sans jamais revenir
seule à la vue d'ensemble. L'Œil n'est dessiné que si la caméra l'a rejoint (eye_on),
et le reste tant qu'il est dans le champ.

Pose = repère (az, el) + point visé F + demi-largeur W du panorama au niveau de F
+ tan du demi-champ horizontal (0 = orthographique). Les rayons partent d'un plan
de départ perpendiculaire à la visée (point O) : les profondeurs restent petites
(précision du float), comme le « camBack » de la vue d'origine.

Horloge : time.monotonic() (l'heure murale saute quand NTP la corrige).
"""
import math, time
import numpy as np
import sim

CAM_BACK = 70000.0          # vue d'ensemble : recul du plan de départ derrière le Soleil
DEPTH_RANGE = 140000.0      # vue d'ensemble : profondeur couverte
PERSP_RANGE = 150000.0      # perspective : profondeur couverte depuis le plan proche
ZOOM_TIME = 3.0             # durée d'un zoom (s)
FAR_TIME = 6.0              # durée d'un voyage vers l'Œil ou depuis lui (~1 300 km)
FAR_TRIP = 100000.0         # au-delà de cette distance, c'est un « voyage lointain »
AZ_TAU, AZ_RATE = 0.4, math.radians(45.0)   # Lune : lissage de l'azimut (s) et vitesse max (rad/s)
EL_RATE = math.radians(30.0)                 # Lune : vitesse max de l'élévation (rad/s)
FAR_LIFT, FAR_LIFT_LEN = 10000.0, 8000.0   # voyage lointain : montée au-dessus du plan (m), sur cette distance
ORBIT_PERIOD = 60.0         # un tour autour de l'astre (s)
ORBIT_ELEV = 0.08           # hauteur de la caméra au-dessus du plan des orbites (rad)
EYE_ELEV = 0.25             # Lune près de l'Œil : un peu plus haut, l'Œil en fond, au-dessus d'elle
EYE_ELEV_EYE = 0.55         # zoom sur l'Œil lui-même : on voit son disque de nuages de biais
EYE_SWAY = 0.6              # près de l'Œil : balancement de la caméra autour de la Lune (rad)
EYE_SWAY_PERIOD = 80.0      # (s)
EYE_SHIFT = 0.06            # près de l'Œil : la Lune est cadrée sous le centre (fraction de W)
HFOV = math.radians(100.0)  # champ horizontal sur tout le panorama
FIT = 6.5                   # demi-largeur visible = FIT x rayon de l'astre
FOV0 = math.radians(0.05)   # perspective quasi orthographique, au départ d'un zoom
NEAR_K = 0.1                # plan proche à 10 % de la distance de l'astre
SUN_GROW = 1.5              # supernova : le cadrage du Soleil passe de son rayon à 2 km en 1,5 s
SYSTEM_R = 25000.0          # rayon du système (tout ce qui bouge autour du Soleil)
# Rayon de cadrage imposé : trou blanc = 39 m, mais les débris de Cravité qui en
# ressortent s'arrêtent à 200–650 m ; la caméra tourne à l'extérieur de ce nuage.
# L'Œil : disque de nuages de 5,8 km ; on le cadre un peu plus serré que FIT x 5,8 km.
FRAME_R = {"wh": 175.0, "eye": 1700.0}
# Astres qui font partie de l'astre visé (pas des obstacles pour l'œil de la caméra)
SAME = {"opc": ("barrel", "muzzle", "fbarrel", "fmuzzle"), "stranger": ("ring",), "ring": ("stranger",)}
NO_OBSTACLE = ("eye", "sat")    # disque plat sous la caméra ; satellite dessiné à part
OBST_MARGIN = 0.12          # marge angulaire autour d'un obstacle (rad)
EL_MAX = 1.3                # jamais tout à fait à la verticale
ZK_MIN, ZK_MAX = 0.22, 12.0 # molette : distance de la caméra (x la distance de cadrage)
ZK_STEP = 1.18              # un cran de molette
ZK_TAU = 0.15               # lissage du zoom molette (s)
DRAG_RAD = 0.004            # glisser : radians par pixel
COAST_TAU = 0.7            # élan après le glisser : la vitesse est divisée par e en 0,7 s
SHIP_UP_NEAR, SHIP_UP_FAR = 60.0, 200.0   # vaisseau à moins de 60 m du sol : planète en bas de l'écran
SHIP_EL, SHIP_EL_MIN = 0.3, 0.12          # vaisseau posé : hauteur de vue (rad), minimum au glisser


def basis(az, el, Q=None):
    """Repère caméra (droite, haut, visée) ; Q (3x3, facultatif) = verticale locale : az/el
    sont alors pris autour de l'axe Q·Y (vaisseau posé : la planète reste en bas de l'écran)."""
    R = sim.rot_y(az)
    cd = R @ np.array([0.0, -math.sin(el), math.cos(el)])
    cr = R @ np.array([1.0, 0.0, 0.0])
    cu = R @ np.array([0.0, math.cos(el), math.sin(el)])
    if Q is not None:
        cr, cu, cd = Q @ cr, Q @ cu, Q @ cd
    return cr, cu, cd


def _rotvec(M):
    c = max(-1.0, min(1.0, (np.trace(M) - 1.0) * 0.5))
    a = math.acos(c)
    if a < 1e-9:
        return np.zeros(3)
    v = np.array([M[2, 1] - M[1, 2], M[0, 2] - M[2, 0], M[1, 0] - M[0, 1]])
    n = float(np.linalg.norm(v))
    if n < 1e-9:                                  # demi-tour : axe = colonne la plus grande de M + I
        B = M + np.eye(3)
        v = B[:, int(np.argmax(np.linalg.norm(B, axis=0)))]
        return v / np.linalg.norm(v) * a
    return v / n * a


def _expm(r):
    a = float(np.linalg.norm(r))
    if a < 1e-12:
        return np.eye(3)
    k = r / a
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * (K @ K)


def slerp_q(A, B, s):
    """Interpolation de deux repères (None = monde)."""
    if A is None and B is None:
        return None
    A = np.eye(3) if A is None else A
    B = np.eye(3) if B is None else B
    return _expm(_rotvec(B @ A.T) * s) @ A


class Pose:
    def __init__(self, az, el, F, W, tanh, overview=False, span=(0.0, 0.0), Q=None):
        self.az, self.el, self.F, self.W, self.tanh = az, el, np.asarray(F, float), float(W), float(tanh)
        self.overview = overview                  # vraie vue d'origine (orthographique)
        self.zoom = 0.0 if overview else 1.0      # 0 = vue d'ensemble, 1 = zoomé (le satellite sort de l'écran)
        self.target = None                        # astre visé (le satellite visé est dessiné comme un astre)
        self.eye_on = False                       # l'Œil de l'univers est-il dessiné ?
        self.Q = Q                                # verticale locale (None = monde)
        self.cr, self.cu, self.cd = basis(az, el, Q)
        # span = (devant F, derrière F) : profondeur à couvrir en plus quand on est loin
        # du système (voyage vers l'Œil) ; (0, 0) = comme avant
        front, back = span
        if self.tanh <= 0.0:
            self.Z0 = CAM_BACK
            self.zs = 0.0
            self.S = self.W
            self.eye = None
            self.far = PERSP_RANGE
        else:
            dist = self.W / self.tanh
            self.Z0 = min(max(0.5 * PERSP_RANGE, front), dist * (1.0 - NEAR_K))
            self.zs = dist - self.Z0              # profondeur du plan proche vue de l'œil
            self.S = self.zs * self.tanh          # demi-largeur du plan proche
            self.eye = self.F - self.cd * dist
            self.far = max(PERSP_RANGE, self.Z0 + back)   # profondeur couverte depuis le plan proche
        self.O = self.F - self.cd * self.Z0       # plan de départ des rayons
        self.cam_back = -float(self.O @ self.cd)  # tdepth = dot(w, cd) + cam_back

    @property
    def persp(self):
        return self.eye is not None

    def eye4(self):
        return (*self.eye, 1.0) if self.persp else (0.0, 0.0, 0.0, 0.0)

    def view_proj(self, total_w, h, panel_x=0.0, w=None):
        """Matrice monde -> clip pour un panneau de largeur w qui commence à panel_x."""
        w = total_w if w is None else w
        asp = total_w / h
        V = np.eye(4)
        V[0, :3], V[1, :3], V[2, :3] = self.cr, self.cu, self.cd
        P = np.zeros((4, 4))
        if not self.persp:
            V[:3, 3] = -V[:3, :3] @ self.O
            V[0, 3] = -self.cr @ self.F; V[1, 3] = -self.cu @ self.F
            P[0, 0] = 1.0 / self.W; P[1, 1] = asp / self.W
            P[2, 2] = 2.0 / DEPTH_RANGE; P[2, 3] = -1.0; P[3, 3] = 1.0
        else:
            V[:3, 3] = -V[:3, :3] @ self.eye
            # plan lointain repoussé seulement si besoin (l'Œil, ~1 300 km) : avec un tampon
            # de profondeur classique la précision dépend surtout du plan proche, pas du lointain
            n, f = self.zs, self.zs + self.far
            P[0, 0] = 1.0 / self.tanh; P[1, 1] = asp / self.tanh
            P[2, 2] = (f + n) / (f - n); P[2, 3] = -2.0 * f * n / (f - n); P[3, 2] = 1.0
        A = np.eye(4)                             # recadrage sur le panneau : x' = a x + b w
        A[0, 0] = total_w / w
        A[0, 3] = (total_w - 2.0 * panel_x) / w - 1.0
        return A @ P @ V

    def screen(self, p):
        """Position normalisée à l'écran (x : -1..1 sur le panorama, y en mêmes unités)
        et profondeur devant la caméra ; None si derrière."""
        q = np.asarray(p, float) - (self.F if not self.persp else self.eye)
        x, y, z = q @ self.cr, q @ self.cu, q @ self.cd
        if not self.persp:
            return np.array([x / self.W, y / self.W]), z + self.Z0
        if z <= 1e-6:
            return None, z
        return np.array([x, y]) / (z * self.tanh), z

    def px_per_m(self, p):
        """Pixels (pour une demi-largeur de panorama de 1) par mètre au point p."""
        if not self.persp:
            return 1.0 / self.W
        z = float((np.asarray(p, float) - self.eye) @ self.cd)
        return 1.0 / (max(z, 1e-3) * self.tanh)

    def sees(self, p, r, aspect=1440.0 / 5120.0):
        """Une sphère (p, r) touche-t-elle le champ de la caméra ?"""
        if not self.persp:
            u, _ = self.screen(p)
            k = r / self.W
            return abs(u[0]) < 1 + k and abs(u[1]) < aspect + k
        z = float((np.asarray(p, float) - self.eye) @ self.cd)
        if z < r:                                 # la caméra est dedans ou presque : visible
            return z > -r
        u, _ = self.screen(p)
        k = r / (z * self.tanh) * 1.2
        return abs(u[0]) < 1 + k and abs(u[1]) < aspect + k


def overview(az=0.0):
    return Pose(az, sim.ELEV, np.zeros(3), sim.HALFW, 0.0, overview=True)


def smootherstep(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


def _lerp(a, b, s):
    return a + (b - a) * s


def _geo(a, b, s):
    return math.exp(_lerp(math.log(a), math.log(b), s))


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def now_s():
    return time.monotonic()


class Controller:
    """État partagé par les écrans : qui est visé, où en est le zoom."""

    def __init__(self):
        self.a = ("over", 0.0)        # départ de la transition en cours
        self.b = ("over", 0.0)        # arrivée (ou état stable)
        self.t0 = -1e9
        self.dur = ZOOM_TIME          # durée de la transition en cours
        self.radius = {}              # rayon de chaque astre (m), donné par le moteur
        self.last = overview()
        self._tpos = self._tbody = None
        self._tnow = 0.0
        self._lastT = None            # temps de boucle de l'image précédente (raccord de boucle)
        self._eye_seen = False        # l'Œil a été rejoint et n'est pas encore sorti du champ
        self._fixed_target = None
        self._pending = None          # zoom demandé sans état : durée à fixer à la 1re image
        self._dk, self._dk_now = 1.0, None   # rapprochement de l'œil (obstacles), lissé
        self._az, self._az_now = None, None  # azimut lissé (caméra accrochée à la Lune)
        self._el, self._el_now = None, None  # élévation lissée (idem)
        self._qm_jump = None                 # dernier saut de la Lune vu (sim.State.qm_jump)
        # réglages à la main par astre : az/el (glisser ; None = rotation auto), zoom molette
        self.man = {}
        self._zk_now = None
        self._vel = np.zeros(2)       # vitesse du glisser (rad/s, az et el), lissée
        self._vel_now = None          # instant du dernier mouvement du glisser
        self._coast = None            # élan en cours : [astre, vitesse, instant]

    # --- états ---
    def _target_R(self, body, st):
        if body == "sun":
            if not st.sun.exploded:
                return float(st.rs)
            # supernova : le rayon de cadrage passe en douceur du Soleil effondré (200 m)
            # à 2 km (avant : saut x10 du cadrage en une image à 1330 s)
            return _lerp(float(st.rs), 2000.0, smootherstep(float(st.tsn) / SUN_GROW))
        r = FRAME_R.get(body) or self.radius.get(body, 300.0)
        if body == "stranger":
            r = max(r, self.radius.get("ring", 0.0))
        return r * float(st.scale.get(body, 1.0))

    def _target_pos(self, body, st):
        return np.zeros(3) if body == "sun" else np.asarray(st.pos[body], float)

    @staticmethod
    def _at_eye(body, st):
        """L'astre visé est-il là-bas, près de l'Œil ?"""
        return body == "eye" or (body == "qm" and bool(getattr(st, "qm_at_eye", False)))

    def _obstacles(self, body, st):
        """(position, rayon) des astres que l'œil de la caméra ne doit pas traverser."""
        out = [(np.zeros(3), (float(st.rs) if not st.sun.exploded else 0.0) * 1.1 + 100.0)]
        skip = (body,) + SAME.get(body, ()) + NO_OBSTACLE
        for k, r in self.radius.items():
            if k in skip or k not in st.pos or not st.visible(k):
                continue
            out.append((np.asarray(st.pos[k], float), r * float(st.scale.get(k, 1.0)) * 1.15 + 30.0))
        return out

    def _clear_el(self, body, st, az, el, dist):
        """Élévation qui évite les obstacles : quand un astre voisin (Léviathe sous le
        lance-sondes, Cravité sous la Lanterne, le Soleil sous la Station solaire…) coupe
        le segment astre -> œil, la caméra monte en douceur par-dessus puis redescend."""
        if body == "sun":
            return el
        Q = self._target_pos(body, st)
        best = el
        for P, Ro in self._obstacles(body, st):
            d = P - Q
            D = float(np.linalg.norm(d))
            if D < 1.0 or Ro <= 0.0:
                continue
            # 0 si l'obstacle est hors de portée du segment, 1 s'il peut le couper
            reach = D - Ro
            x = (dist * 1.2 - reach) / (dist * 0.3)
            k = smootherstep(x)
            if k <= 0.0:
                continue
            alpha = math.asin(min(Ro / D, 0.999)) + OBST_MARGIN
            u = d / D
            el_u = math.asin(max(-1.0, min(1.0, u[1])))
            az_u = math.atan2(-u[0], -u[2])       # même paramétrage que -cd(az, el)
            dz = abs(_wrap(az - az_u))
            width = 2.2 * alpha / max(math.cos(el_u), 0.2)
            # seulement pour un obstacle à peu près à hauteur de la caméra (planète sous son
            # satellite : orbites à plat) ; sinon c'est _dolly qui rapproche l'œil
            kp = smootherstep((0.45 - abs(el_u)) / 0.2)
            if dz >= width or kp <= 0.0:
                continue
            peak = min(el_u + alpha, EL_MAX)
            if peak <= el:
                continue
            best = max(best, el + (peak - el) * smootherstep(1.0 - dz / width) * k * kp)
        return min(best, EL_MAX)

    def _ship_frame(self, st):
        """Vaisseau posé (ou au ras d'un astre) : (Q, w) ; Q fait de la verticale locale l'axe
        Y de la caméra (planète en bas de l'écran), w = 1 au sol, 0 loin (repère du monde)."""
        if "ship" not in st.pos:
            return None, 0.0
        P = np.asarray(st.pos["ship"], float)
        best = None
        for k, r in self.radius.items():
            if k == "ship" or k not in st.pos or not st.visible(k):
                continue
            C = np.asarray(st.pos[k], float)
            gap = float(np.linalg.norm(P - C)) - r * float(st.scale.get(k, 1.0))
            if best is None or gap < best[0]:
                best = (gap, C)
        if best is None:
            return None, 0.0
        gap, C = best
        w = smootherstep((SHIP_UP_FAR - gap) / (SHIP_UP_FAR - SHIP_UP_NEAR))
        if w <= 0.0:
            return None, 0.0
        u = (P - C) / max(float(np.linalg.norm(P - C)), 1e-9)
        ax = np.cross([0.0, 1.0, 0.0], u)
        n = float(np.linalg.norm(ax))
        ang = math.acos(max(-1.0, min(1.0, float(u[1]))))
        ax = ax / n if n > 1e-9 else np.array([1.0, 0.0, 0.0])
        return _expm(ax * ang * w), w

    def _dolly(self, p, st, body, now):
        """Filet de sécurité : si un astre coupe le segment point visé -> œil, l'œil avance
        vers le point visé (même champ : l'astre visé paraît plus gros). Zone tampon de
        50 % du rayon de l'obstacle, puis lissage dans le temps (pas d'à-coup)."""
        k = 1.0
        if p.persp and not p.overview and body is not None:
            F = p.F
            v = -p.cd
            dist = p.W / p.tanh
            lim = dist
            for P, Ro in self._obstacles(body, st):
                w = F - P
                # point visé dans l'obstacle (ou sur son bord) : rien à faire ; la contrainte
                # s'installe progressivement quand il en sort (Lune au ras du Soleil géant)
                fin = smootherstep((math.sqrt(float(w @ w)) - Ro) / (0.1 * Ro))
                if fin <= 0.0:
                    continue
                tc = -float(w @ v)                # distance (le long du rayon) du point le plus proche
                if tc <= 0.0:                     # l'obstacle est derrière le point visé
                    continue
                dp = math.sqrt(max(float(w @ w) - tc * tc, 0.0))
                Ro2 = Ro * 2.0
                if dp >= Ro2:
                    continue
                margin = 0.05 * Ro + 20.0
                # seulement si l'œil est au niveau de l'obstacle : œil loin derrière =
                # l'obstacle passe simplement devant (station solaire devant le Soleil)
                de = float(np.linalg.norm(w + v * dist))
                near = smootherstep((1.6 * Ro + margin - de) / (0.6 * Ro))
                if near <= 0.0:
                    continue
                # contrainte progressive, continue (y compris au passage dp = Ro : avant,
                # saut du cadrage quand le rayon entrait dans la marge du Soleil géant)
                soft = smootherstep((Ro2 - dp) / (Ro2 - Ro)) * smootherstep(tc / (0.5 * Ro)) * fin * near
                l = _lerp(max(dist, tc), tc - math.sqrt(max(Ro * Ro - dp * dp, 0.0)) - margin, soft)
                lim = min(lim, l)
            lim = max(lim, 0.25 * dist)           # jamais plus de 4 fois plus près
            # seulement en vraie perspective : au début d'un zoom (quasi orthographique),
            # l'œil est très loin et les astres entre lui et la cible sont simplement devant
            # (l'œil lui-même contourne les astres : _push_eye)
            k = _lerp(1.0, lim / dist, smootherstep((p.tanh - 0.3) / 0.6))
        # lissage (pose() est appelée pour chaque écran : dt = 0 la 2e fois)
        dt = max(now - self._dk_now, 0.0) if self._dk_now is not None else 1e9
        tau = 0.12 if k < self._dk else 1.0       # on avance vite, on recule doucement
        self._dk += (k - self._dk) * (1.0 - math.exp(-dt / tau))
        self._dk_now = now
        if self._dk >= 1.0 - 1e-6:
            return p
        q = Pose(p.az, p.el, p.F, p.W * self._dk, p.tanh, span=self._span(p.az, p.el, p.F, self._eye_seen, p.Q), Q=p.Q)
        q.zoom, q.target = p.zoom, p.target
        return q

    def _pose_of(self, spec, st, now):
        kind = spec[0]
        if kind == "over":
            return overview(spec[1])
        if kind == "fixed":
            return spec[1]
        _, body, az0, t_orbit = spec
        az = az0 + 2 * math.pi * (now - t_orbit) / ORBIT_PERIOD
        R = self._target_R(body, st)
        W = FIT * R
        m = self.man.get(body)
        if m is not None:
            W *= m["zk"]
            if m["az"] is not None:               # orienté à la main : pas d'auto
                F = self._target_pos(body, st)
                Q, w = self._ship_frame(st) if body == "ship" else (None, 0.0)
                m["el"] = max(m["el"], _lerp(-EL_MAX, SHIP_EL_MIN, w))   # jamais sous le sol
                p = Pose(m["az"], m["el"], F, W, math.tan(HFOV / 2), span=self._span(m["az"], m["el"], F, self._eye_seen or self._at_eye(body, st), Q), Q=Q)
                p.target = body
                return p
        el = EYE_ELEV_EYE if body == "eye" else ORBIT_ELEV
        e = 0.0
        if body == "qm":
            # e = 1 près de l'Œil : de l'autre côté de la Lune, l'Œil en fond, avec un
            # balancement lent (au lieu de tourner)
            e = float(getattr(st, "qm_eye", 1.0 if self._at_eye(body, st) else 0.0))
            if e > 0.0:
                d = sim.EYE_POS - self._target_pos(body, st)
                az_e = math.atan2(d[0], d[2]) + EYE_SWAY * math.sin(2 * math.pi * (now - t_orbit) / EYE_SWAY_PERIOD)
                az = math.atan2(_lerp(math.sin(az), math.sin(az_e), e), _lerp(math.cos(az), math.cos(az_e), e))
            az = self._follow_az(az, now)
            el = _lerp(ORBIT_ELEV, EYE_ELEV, e)
        Q, w = self._ship_frame(st) if body == "ship" else (None, 0.0)
        if w < 1.0:
            el = self._clear_el(body, st, az, el, W / math.tan(HFOV / 2))
        if w > 0.0:                               # posé : vue plongeante, autour de la verticale locale
            el = _lerp(el, SHIP_EL, w)
        if body == "qm":
            el = self._follow_el(el, now)
        F = self._target_pos(body, st)
        if e > 0.0:
            # la Lune un peu plus bas dans l'image, pour laisser le centre de l'Œil en haut
            F = F + basis(az, el)[1] * (EYE_SHIFT * W * e)
        p = Pose(az, el, F, W, math.tan(HFOV / 2), span=self._span(az, el, F, self._eye_seen or self._at_eye(body, st), Q), Q=Q)
        p.target = body
        return p

    def _follow_az(self, az, now):
        """Azimut de la caméra accrochée à la Lune : suit la consigne sans à-coup (le
        passage cadrage planète -> cadrage Œil peut tourner vite), vitesse plafonnée."""
        if self._az_now is None or now - self._az_now > 1.0 or self._az is None:
            self._az, self._az_now = az, now
            return az
        dt = max(now - self._az_now, 0.0)
        self._az_now = now
        want = self._az + _wrap(az - self._az)
        step = (want - self._az) * (1.0 - math.exp(-dt / AZ_TAU))
        lim = AZ_RATE * dt
        self._az += max(-lim, min(lim, step))
        return self._az

    def _follow_el(self, el, now):
        """Élévation de la caméra accrochée à la Lune : même lissage que l'azimut (la bosse
        par-dessus un astre peut monter vite quand la Lune part en voyage)."""
        if self._el is None or self._el_now is None or now - self._el_now > 1.0:
            self._el, self._el_now = el, now
            return el
        dt = max(now - self._el_now, 0.0)
        self._el_now = now
        step = (el - self._el) * (1.0 - math.exp(-dt / AZ_TAU))
        lim = EL_RATE * dt
        self._el += max(-lim, min(lim, step))
        return self._el

    def _span(self, az, el, F, with_eye, Q=None):
        """Profondeur à couvrir devant/derrière F pour voir à la fois le système et l'Œil
        quand on est loin (voyage, Œil) ; (0, 0) près du système (rien ne change)."""
        cd = basis(az, el, Q)[2]
        front = back = 0.0
        pts = ((np.zeros(3), SYSTEM_R),) + (((sim.EYE_POS, sim.EYE_R * 1.2),) if with_eye else ())
        for P, r in pts:
            z = float((P - F) @ cd)
            front = max(front, -z + r)
            back = max(back, z + r)
        if front <= 0.5 * PERSP_RANGE and back <= 0.5 * PERSP_RANGE:
            return (0.0, 0.0)
        return (front, back)

    def target(self):
        return self.b[1] if self.b[0] == "orbit" else None

    def busy(self, now=None):
        return (now_s() if now is None else now) - self.t0 < self.dur

    def pose(self, st, now=None):
        now = now_s() if now is None else now
        body = self.target()
        self._coast_step(body, now)
        T = float(st.T)
        # Raccord de boucle (T 1367,9 -> 0, pendant le noir) : on se recale sans voyage
        wrapped = self._lastT is not None and T < self._lastT - 1.0
        self._lastT = T
        if wrapped:
            if self.busy(now):
                self.t0 = now - self.dur          # transition en cours : terminée d'un coup
            self.a = self.b
            self._fixed_target = None
            self._tpos = self._target_pos(body, st) if body is not None else None
            self._tbody, self._tnow = body, now
        if self._pending is not None:
            cur, pb = self._pending
            self._pending = None
            if pb == body:
                self.dur = self._trip(cur, self._target_pos(body, st))
        # La Lune s'est téléportée (yeux fermés, sim.qm_blink) : la caméra accrochée à
        # elle saute avec elle, sans lissage (on rouvre les yeux sur le nouveau cadrage)
        jumped = self._qm_jump is not None and st.qm_jump != self._qm_jump
        self._qm_jump = st.qm_jump
        if jumped and self._anchor() == "qm":
            self._az = self._el = self._dk_now = None
            self._eye_seen = False
        if body is not None and not self._alive(body, st):
            self.zoom_out(now)                    # l'astre a disparu : retour à la vue d'ensemble
        elif body is not None:
            # saut brusque de l'astre (Lune quantique) : la caméra le rejoint par un
            # voyage au lieu de sauter avec lui (vers l'Œil et retour : voyage plus long)
            q = self._target_pos(body, st)
            if self._tpos is not None and self._tbody == body and body != "qm":
                # (sauf la Lune : elle saute yeux fermés et la caméra saute avec elle)
                jump = float(np.linalg.norm(q - self._tpos))
                if jump > max(2.0 * self._target_R(body, st), 300.0) + 500.0 * abs(now - self._tnow):
                    self._fixed_target = None
                    self.a = ("fixed", self.last); self._dk = 1.0   # la pose figée est déjà rapprochée
                    self.t0 = now
                    self.dur = FAR_TIME if jump > FAR_TRIP else ZOOM_TIME
            self._tpos, self._tbody, self._tnow = q, body, now
        # zoom molette lissé
        dt = max(now - self._zk_now, 0.0) if self._zk_now is not None else 0.0
        self._zk_now = now
        for m in self.man.values():
            m["zk"] = math.exp(_lerp(math.log(m["zk"]), math.log(m["zg"]), 1.0 - math.exp(-dt / ZK_TAU)))
        s = (now - self.t0) / self.dur
        if s >= 1.0:
            keep = self.target()
            for k in [k for k in self.man if k != keep]:
                del self.man[k]
            p = self._pose_of(self.b, st, now)
        else:
            # poussée de l'œil, ramenée à zéro sur la fin (la pose d'arrivée est déjà sûre)
            p = self._push_eye(self._blend(st, now, smootherstep(s)), st, self._anchor(),
                               smootherstep((1.0 - s) / 0.2))
        p = self._dolly(p, st, self._anchor(), now)
        # L'Œil : allumé dès que la caméra vise quelque chose là-bas, éteint seulement quand
        # il sort du champ (pas de disparition visible) ou en vue d'ensemble
        there = any(spec[0] == "orbit" and self._at_eye(spec[1], st) for spec in (self.a, self.b) if s < 1.0 or spec is self.b)
        if there:
            self._eye_seen = True
        elif self._eye_seen and (p.overview or not p.sees(sim.EYE_POS, sim.EYE_R)):
            self._eye_seen = False
        p.eye_on = self._eye_seen and not p.overview
        if p.eye_on and p.persp:                  # plan lointain jusqu'à l'Œil
            z = float((sim.EYE_POS - p.eye) @ p.cd) + sim.EYE_R * 1.2
            p.far = max(p.far, z - p.zs)
        self.last = p
        return p

    def _alive(self, body, st):
        if body in ("sun", "opc", "eye", "qm"):  # la Lune quantique existe toujours (près de l'Œil à l'état 5)
            return True
        return st.visible(body)

    def _anchor(self):
        for spec in (self.b, self.a):
            if spec[0] == "orbit":
                return spec[1]
        return self._fixed_target

    def _blend(self, st, now, s):
        A, B = self._pose_of(self.a, st, now), self._pose_of(self.b, st, now)
        if s <= 0.0:
            return A
        tA = A.tanh if A.persp else math.tan(FOV0 / 2)
        tB = B.tanh if B.persp else math.tan(FOV0 / 2)
        # le champ s'ouvre surtout au début du zoom (vers l'astre), se ferme à la fin (retour)
        sf = s ** 0.6 if tB > tA else 1.0 - (1.0 - s) ** 0.6
        tanh = _geo(tA, tB, sf)
        # azimut : par le plus court chemin (l'orbite libre et le cadrage de l'Œil
        # peuvent différer de plusieurs tours)
        az, el = A.az + _wrap(B.az - A.az) * s, _lerp(A.el, B.el, s)
        Qb = slerp_q(A.Q, B.Q, s)
        cr, cu, cd = basis(az, el, Qb)
        W = _geo(A.W, B.W, s)
        both = self.a[0] in ("orbit", "fixed") and self.b[0] == "orbit"
        body = self._anchor()
        F = None
        if body is not None and not both:
            Q = self._target_pos(body, st)
            uA, zA = A.screen(Q)
            uB, zB = B.screen(Q)
            if uA is not None and uB is not None:
                u = _lerp(uA, uB, s)
                F = Q - W * (u[0] * cr + u[1] * cu)
        if F is None:                             # d'un astre à l'autre : on voyage, en reculant un peu
            F = _lerp(A.F, B.F, s)
            far = 0.6 * float(np.linalg.norm(B.F - A.F))
            if far > 0.6 * FAR_TRIP:              # voyage lointain (Œil) : recul réparti en échelle log
                W = math.exp(math.log(W) + max(math.log(far / W), 0.0) * math.sin(math.pi * s))
                # on sort du plan des orbites en partant (et on y revient en arrivant) :
                # le trajet passe au-dessus du Soleil et des planètes au lieu de les traverser
                L = far / 0.6
                u = s * L
                # (montée plus raide que l'avance : ~75° au départ)
                rise = lambda x: 1.0 - (1.0 - min(max(x, 0.0), 1.0)) ** 3
                F = F + np.array([0.0, FAR_LIFT, 0.0]) * rise(u / FAR_LIFT_LEN) * rise((L - u) / FAR_LIFT_LEN)
            else:
                W = W + max(far - W, 0.0) * math.sin(math.pi * s)
            F = self._push_out(F, A.F, B.F, st, body)
        with_eye = self._eye_seen or any(sp[0] == "orbit" and self._at_eye(sp[1], st) for sp in (self.a, self.b))
        p = Pose(az, el, F, W, tanh, span=self._span(az, el, F, with_eye, Qb), Q=Qb)
        p.zoom = _lerp(A.zoom, B.zoom, s)
        p.target = B.target if B.target is not None else A.target
        return p

    def _push_eye(self, p, st, body, w=1.0):
        """Transition : l'œil de la caméra contourne les astres (ex. zoom depuis la vue
        d'ensemble sur la Lune près d'Ember quand le Soleil est derrière l'œil : en
        arrivant de loin, l'œil le traverserait). Même poussée radiale douce que
        _push_out, appliquée à l'œil ; on garde le point visé, la distance et le champ,
        seule la direction de visée tourne un peu."""
        if not p.persp or p.overview or body is None or w <= 0.0:
            return p
        F, dist = p.F, p.W / p.tanh
        e = p.eye.copy()
        moved = False
        for _ in range(2):
            for P, Ro in self._obstacles(body, st):
                gap = float(np.linalg.norm(F - P)) - Ro
                if gap <= 1.0:                    # point visé contre l'astre : rien à faire
                    continue
                k = min(0.3 * Ro, 0.9 * gap)
                v = e - P
                d = float(np.linalg.norm(v))
                if d >= Ro + k or d < 1e-6:
                    continue
                nd = Ro if d <= Ro - k else d + (Ro + k - d) ** 2 / (4.0 * k)
                e = P + v * (_lerp(d, nd, w) / d)
                moved = True
            if not moved:
                return p
            u = e - F
            e = F + u * (dist / max(float(np.linalg.norm(u)), 1e-9))
        cd = -(e - F) / dist
        if p.Q is not None:
            cd = p.Q.T @ cd                       # az/el dans le repère local
        az = p.az + _wrap(math.atan2(cd[0], cd[2]) - p.az)
        el = -math.asin(max(-1.0, min(1.0, float(cd[1]))))
        q = Pose(az, el, F, p.W, p.tanh, span=self._span(az, el, F, self._eye_seen, p.Q), Q=p.Q)
        q.zoom, q.target = p.zoom, p.target
        return q

    def _push_out(self, F, FA, FB, st, body):
        """Voyage : le point visé contourne les astres au lieu de les traverser (ex. le
        Soleil sur le chemin d'Ember vers l'Œil). Poussée radiale douce (C1) jusqu'à la
        surface de l'obstacle, sans effet aux deux bouts du voyage."""
        for P, Ro in self._obstacles(body, st):
            gap = min(np.linalg.norm(FA - P), np.linalg.norm(FB - P)) - Ro
            if gap <= 1.0:                        # départ ou arrivée contre l'astre : on l'ignore
                continue
            k = min(0.3 * Ro, 0.9 * gap)          # zone douce : nulle aux deux bouts du voyage
            v = F - P
            d = float(np.linalg.norm(v))
            if d >= Ro + k or d < 1e-6:
                continue
            nd = Ro if d <= Ro - k else d + (Ro + k - d) ** 2 / (4.0 * k)
            F = P + v * (nd / d)
        return F

    def _trip(self, cur, dest):
        """Durée d'une transition : plus longue pour aller vers l'Œil ou en revenir."""
        return FAR_TIME if float(np.linalg.norm(np.asarray(dest) - cur.F)) > FAR_TRIP else ZOOM_TIME

    # --- actions ---
    def zoom_to(self, body, now=None, st=None):
        now = now_s() if now is None else now
        cur = self.last
        if self.busy(now):
            self._fixed_target = self._anchor()
            self.a = ("fixed", cur); self._dk = 1.0
        elif self.b[0] == "orbit":
            self.a = self.b
        else:
            self.a = ("over", self.b[1])
        self.b = ("orbit", body, cur.az, now)
        self.man.pop(body, None)
        self.t0 = now
        # durée fixée à la première image (on connaît alors la position de l'astre :
        # l'Œil et la Lune près de lui sont à ~1 300 km, voyage plus long)
        self.dur = ZOOM_TIME
        self._pending = (cur, body)
        if st is not None:
            self.dur = self._trip(cur, self._target_pos(body, st)); self._pending = None
        self._tpos, self._tbody, self._tnow = None, body, now

    def zoom_out(self, now=None):
        now = now_s() if now is None else now
        if self.b[0] == "over":
            return
        cur = self.last
        k = round(cur.az / (2 * math.pi))
        if self.busy(now):
            self._fixed_target = self._anchor()
            self.a = ("fixed", cur); self._dk = 1.0
        else:
            self.a = self.b
        self.b = ("over", 2 * math.pi * k)
        self.t0 = now
        self._pending = None
        self.dur = self._trip(cur, np.zeros(3))

    def wheel(self, dy, now=None):
        """Molette sur l'astre visé : dy > 0 = recule, < 0 = avance. Reculer au-delà du
        maximum ramène à la vue d'ensemble."""
        body = self.target()
        if body is None or self.busy(now):
            return
        m = self.man.setdefault(body, {"az": None, "el": None, "zk": 1.0, "zg": 1.0})
        if dy > 0 and m["zg"] >= ZK_MAX - 1e-6:
            self.zoom_out(now)
            return
        m["zg"] = min(max(m["zg"] * ZK_STEP ** dy, ZK_MIN), ZK_MAX)

    def drag(self, dx, dy, now=None):
        """Glisser (pixels depuis la dernière fois) : tourne autour de l'astre visé."""
        body = self.target()
        if body is None or self.busy(now):
            if not getattr(self, "_drag_warned", False):
                self._drag_warned = True
                print(f"glisser ignoré : {'pas de cible' if body is None else 'transition en cours'}", flush=True)
            return
        self._drag_warned = False
        now = now_s() if now is None else now
        self._coast = None
        m = self.man.setdefault(body, {"az": None, "el": None, "zk": 1.0, "zg": 1.0})
        if m["az"] is None:
            m["az"], m["el"] = self.last.az, self.last.el
        m["az"] += DRAG_RAD * dx
        m["el"] = min(max(m["el"] + DRAG_RAD * dy, -EL_MAX), EL_MAX)
        # vitesse lissée sur ~50 ms (les mouvements arrivent par paquets, une fois par image)
        if self._vel_now is not None and now - self._vel_now < 0.15:
            dt = max(now - self._vel_now, 1e-3)
            a = 1.0 - math.exp(-dt / 0.05)
            self._vel += (np.array([dx, dy]) * DRAG_RAD / dt - self._vel) * a
        else:
            self._vel = np.zeros(2)
        self._vel_now = now

    def release(self, now=None):
        """Fin du glisser : la rotation continue sur son élan puis ralentit."""
        now = now_s() if now is None else now
        body = self.target()
        if body is None or self._vel_now is None or now - self._vel_now > 0.08:
            self._vel_now = None                  # souris arrêtée avant de lâcher : pas d'élan
            return
        v = self._vel.copy()
        v[0] = max(-4.0, min(4.0, v[0])); v[1] = max(-2.0, min(2.0, v[1]))
        if float(np.hypot(*v)) > 0.05:
            self._coast = [body, v, now]
        self._vel_now = None

    def stop_coast(self):
        self._coast = None

    def _coast_step(self, body, now):
        c = self._coast
        if c is None:
            return
        cb, v, t = c
        m = self.man.get(cb)
        if cb != body or m is None or m["az"] is None or self.busy(now):
            self._coast = None
            return
        dt = now - t
        if dt <= 0.0:
            return
        # intégrale exacte d'une vitesse qui décroît en exp(-t/tau)
        k = math.exp(-dt / COAST_TAU)
        d = v * COAST_TAU * (1.0 - k)
        m["az"] += float(d[0])
        el = m["el"] + float(d[1])
        if abs(el) > EL_MAX:                      # butée en hauteur : l'élan vertical s'arrête
            v[1] = 0.0
        m["el"] = min(max(el, -EL_MAX), EL_MAX)
        v *= k
        c[2] = now
        if float(np.hypot(*v)) < 0.01:
            self._coast = None

    def click(self, body, now=None, st=None):
        """body = astre sous le pointeur (None = rien)."""
        if body is None or body == self.target():
            self.zoom_out(now)
        else:
            self.zoom_to(body, now, st)
