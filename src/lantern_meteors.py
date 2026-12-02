"""Roches volcaniques de la Lanterne (MeteorLauncher / MeteorController du jeu).

Dans le jeu (Sector_VM/Effects_VM/VolcanoPivot (0..3)/MeteorLauncher) :
- 4 volcans, chacun tire une roche toutes les U(min, max) s (10,1-25,5 s), exactement dans
  l'axe Y local du pivot, depuis (1,2 ; 75 ; 3,7), à U(100, 200) m/s + la vitesse du sol ;
  les particules du volcan partent 2,3 s avant la roche ;
- forces (MeteorController.Initialize) : SEULE la gravité de Cravité (10x300/r, sans limite
  de distance, la roche hérite de l'accélération de Cravité = chute libre avec elle) et le
  frottement de l'air de Cravité, partout (densité 1,2, air qui tourne avec la planète) :
  dv/dt = 0,5 x 1,2 x 0,00392 x |u| u, u = vitesse de l'air - vitesse de la roche. La roche
  est vite freinée et retombe sur Cravité en 20 à 70 s (vitesse limite ~36 m/s) ;
- chaleur 1 au départ, -1/30 par s, + |u| x 1,2 / 500 par s : elle reste incandescente ;
  traînée de fumée (6 bouffées/s, 4 s, 50 m) ; collisions ignorées pendant 1,5 s ;
- impact : la roche disparaît, lumière orange (1 ; 0,46 ; 0,02, portée 150 m), gerbes de lave
  (100 et 150 m, 1,3 s) et 8 jets d'éclats (75 m/s, 1,3 s) ; 60 à 80 points de dégâts.

Ici : trajectoires calculées à l'avance pour la boucle, dans le repère de Cravité, jusqu'au
vrai sol (lancer de rayon sur les maillages du proxy : 82 morceaux détachables + pôles et
Carrefour fixes). Chaque roche qui frappe un morceau lui retire U(60, 80) points
(FragmentIntegrity : points de vie du jeu ± aléa, parents/enfants, morceau quantique minuté) ;
à 0 il se détache 0,1 s plus tard (DetachableFragment) : il garde la vitesse du sol, seule la
gravité de Cravité agit, et son frottement passe de 10000 à 10 en 5 s (FragmentDragAnimator) :
il reste d'abord en place puis tombe vers le trou noir (r < 40 m) et ressort du trou blanc.
Une roche qui arrive sur un trou (morceau déjà parti) passe à travers.
"""
import math, threading
import numpy as np
import sim

PIVOTS = [  # (quaternion x, y, z, w du VolcanoPivot, intervalle min, max)
    ((0.0589, -0.5507, -0.1165, 0.8244), 10.13, 25.17),
    ((-0.3972, -0.3791, 0.3469, 0.7604), 10.23, 25.31),
    ((-0.1093, 0.3088, 0.9021, 0.2808), 10.37, 25.41),
    ((0.0142, 0.2632, 0.9608, -0.0864), 10.43, 25.51),
]
LAUNCH_LOCAL = np.array([1.2, 75.0, 3.7])
SPEED = (100.0, 200.0)
PRE = 2.3                        # particules du volcan avant le départ de la roche
NO_COLLIDE = 1.5                 # _nonCollisionDuration
DT = 0.1
LIFE = 90.0                      # au-delà, une roche perdue s'éteint (le jeu recycle sa réserve)
G_BH = 10.0 * 300.0              # gravité linéaire de Cravité : 10 x 300 / r
KD = 0.5 * 1.2 * 0.00392         # frottement de l'air de Cravité (FluidDetector, dragFactor 1)
BH_R, LANTERN_R = 298.0, 125.0   # sols (croûte de Cravité, Lanterne)
BH_OUT = 345.0                   # au-dessous : lancer de rayon sur les vrais maillages
HOLE_R = 40.0                    # trou noir de Cravité (BlackHoleRenderer ~39 m)
DAMAGE = (60.0, 80.0)            # _minDamage, _maxDamage

# rendu (valeurs du prefab Prefab_VM_MoltenMeteor)
# La roche est le vrai maillage Meteor_Whole (~25 x 18 x 18 m, matériau Volcanic Meteor) dessiné
# par render.py : en vol sa chaleur reste à 1 (refroidissement 1/30 par s compensé dès 28 m/s
# d'air), donc _Glow = _GlowWidth = 1 : toute la roche brille (_EmissionColor). Elle tourne à
# 2 rad/s autour de l'axe Z du volcan (MeteorLauncher : angularVelocity = forward x 2).
# MeteorGlowLight et MeteorImpactLight sont des lumières (elles éclairent le sol), pas des halos.
# La couche de choc (ShockLayerController) ne s'allume pas : ni Cravité ni la Lanterne n'ont de
# ShockLayerRuleset.
GLOW = np.array([4.59, 0.34, 0.0])        # _EmissionColor de la lave de la roche
IMPACT = np.array([1.0, 0.46, 0.02])      # MeteorImpactLight, portée 150 m
LAVA = np.array([0.64, 0.2, 0.0])         # Effects_BH_MeteorLava / MeteorJuice
SPIN = 2.0                                # rad/s
ROCK_D = 25.0                             # plus grande dimension de la roche (m)
ROCK_W = 16.0                             # vignette de secours quand la roche fait < 2 px
# fumée (MeteorParticles_SmokeTrail + matériau Effects_VM_MeteorSmoke_mat, shader Particles/Cutoff) :
# bouffées OPAQUES découpées (pas de transparence), éclairées par le Soleil ; 6/s (densité 1,2),
# 4 s, taille 50 x 3 x (0,2 -> 1) = 30 -> 150 m, alpha 0 -> 1 (2,8 %) -> 0, vignette au hasard
# de l'atlas 4 x 4, rotation au hasard + 5 à 15 °/s.
SMOKE_RATE, SMOKE_LIFE = 6.0, 4.0
SMOKE_SIZE = (30.0, 150.0)
SMOKE_SPIN = (0.0873, 0.2618)
SPLASH = 1.3                              # durée des gerbes de lave et des éclats
SHRAP_N, SHRAP_V = 8, 75.0
FLASH = 1.6                               # lumière d'impact : 0 -> max en 0,1 s puis s'éteint
GAIN = 1.0
STAR, SAND, STREAK = 0, 3, 4


def _q2m(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


_PIV = [_q2m(q) for q, _, _ in PIVOTS]


def _rot(k, T):
    """Orientation d'un astre (même calcul que sim.State : rotation propre)."""
    w, axis = sim.SPIN[k]
    return sim.angle_axis(sim.R0(k) @ axis, w * T * sim.K) @ sim.R0(k)


def _omega(k):
    w, axis = sim.SPIN[k]
    a = sim.R0(k) @ axis
    return a / np.linalg.norm(a) * w * sim.K


def _pv(k, ts):
    P, V, _ = sim._orbit_pva(k, np.asarray(ts, float).ravel())
    return P.reshape(np.shape(ts) + (3,)), V.reshape(np.shape(ts) + (3,))


def _launch(j, t):
    """Point de départ et vitesse du sol du volcan j à l'instant t (monde) ; direction de tir."""
    Pl, Vl = _pv("lantern", t)
    R = _rot("lantern", t)
    r = R @ (_PIV[j] @ LAUNCH_LOCAL)
    d = R @ (_PIV[j] @ np.array([0.0, 1.0, 0.0]))
    return Pl + r, Vl + np.cross(_omega("lantern"), r), d


_LTAB = None


def _lantern_rel(idx):
    """Position de la Lanterne par rapport à Cravité, au pas DT (table sur toute la boucle)."""
    global _LTAB
    if _LTAB is None:
        ts = np.arange(int((sim.CYCLE + LIFE + 200.0) / DT)) * DT
        _LTAB = _pv("lantern", ts)[0] - _pv("bh", ts)[0]
    return _LTAB[np.clip(idx, 0, len(_LTAB) - 1)]


def _fly(t0, x0, v0, steps, store=True, r_bh=BH_R):
    """Intègre n roches dans le repère de Cravité (qui tombe librement : sa propre gravité et
    son air seulement, comme dans le jeu). t0 (n,), x0, v0 (n,3) dans le monde. Renvoie
    positions relatives à Cravité (n,steps,3) ou None, pas d'impact (-1 si aucun), astre
    touché (0 Cravité, 1 Lanterne), point d'impact relatif."""
    n = len(t0)
    Pb, Vb = _pv("bh", t0)
    x, v = x0 - Pb, v0 - Vb
    w = _omega("bh")
    i0 = np.round(t0 / DT).astype(int)
    X = np.zeros((n, steps, 3), np.float32) if store else None
    hit = np.full(n, -1); who = np.zeros(n, int); xh = np.zeros((n, 3))
    alive = np.ones(n, bool)
    for s in range(steps):
        if store:
            X[:, s] = x
        r = np.linalg.norm(x, axis=1)
        dl = np.linalg.norm(x - _lantern_rel(i0 + s), axis=1)
        hb = alive & (r < r_bh); hl = alive & (dl < LANTERN_R) & (s * DT > NO_COLLIDE)
        h = hb | hl
        hit[h] = s; who[hl & ~hb] = 1; xh[h] = x[h]
        alive &= ~h
        if not alive.any():
            if store:
                X[:, s + 1:] = X[:, s:s + 1]
            break
        u = np.cross(w, x) - v                     # air de Cravité (tourne avec elle) - roche
        a = -G_BH / np.maximum(r, 40.0)[:, None] ** 2 * x + KD * np.linalg.norm(u, axis=1, keepdims=True) * u
        v = np.where(alive[:, None], v + a * DT, v)
        x = np.where(alive[:, None], x + v * DT, x)
    return X, hit, who, xh


def _hash(i, k):
    return math.sin(i * 12.9898 + k * 78.233) * 43758.5453 % 1.0


def _seg_hit(o, e, V0, E1, E2):
    """Premier triangle coupé par le segment o -> e : (fraction 0-1, indice local) ou None."""
    d = e - o
    p = np.cross(d, E2)
    det = (E1 * p).sum(1)
    ok = np.abs(det) > 1e-9
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    sv = o - V0
    u = (sv * p).sum(1) * inv
    q = np.cross(sv, E1)
    v = (q @ d) * inv
    t = (E2 * q).sum(1) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
    if not hit.any():
        return None
    j = np.where(hit)[0]
    k = j[np.argmin(t[j])]
    return float(t[k]), int(k)


def _fall_profile(r0):
    """Chute d'un morceau détaché (repère tournant de Cravité, le long du rayon) : temps et
    distance parcourue, jusqu'au trou noir. Frottement : facteur 10000 -> 10 en 5 s (t²)."""
    h = 0.05
    ts, ss = [0.0], [0.0]
    s_, v = 0.0, 0.0
    t = 0.0
    while r0 - s_ > HOLE_R and t < 120.0:
        f = min(1.0, t / 5.0) ** 2
        k = KD * (10000.0 + (10.0 - 10000.0) * f)
        g = G_BH / max(r0 - s_, HOLE_R)
        v = (v + g * h) / (1.0 + k * abs(v) * h)       # semi-implicite (frottement très fort au début)
        s_ += v * h; t += h
        ts.append(t); ss.append(s_)
    return np.array(ts), np.array(ss)


class Meteors:
    def __init__(self):
        self.loop = None
        self.data = None
        self._th = None
        self.info = []               # morceaux (bh_fragments.json) : points de vie, enfants…
        self.geo = None              # triangles du sol (repère de Cravité) et leur morceau (-1 = fixe)
        self.r0 = None               # distance au centre de chaque morceau
        self.detach = None           # instant de détachement de chaque morceau (inf = tient)
        self.prof = {}

    def setup_bh(self, info, r0, tris, tid):
        """info : liste du jeu (bh_fragments.json) ; r0 : rayon de chaque morceau ; tris (N,3,3)
        et tid (N,) : triangles du sol de Cravité et indice du morceau (-1 = croûte fixe)."""
        ix = {f["path"]: k for k, f in enumerate(info)}
        self.info = [dict(f, children=[ix[c] for c in f["children"] if c in ix]) for f in info]
        self.r0 = np.asarray(r0, float)
        T = np.asarray(tris, np.float32)
        cen = T.mean(1)
        self.geo = dict(V0=T[:, 0], E1=T[:, 1] - T[:, 0], E2=T[:, 2] - T[:, 0], cen=cen,
                        rad=np.linalg.norm(T - cen[:, None], axis=2).max(1), tid=np.asarray(tid, int))
        self.prof = {}
        for k, r in enumerate(self.r0):
            self.prof[k] = _fall_profile(r)

    # --- dégâts (FragmentIntegrity / TimedFragmentIntegrity du jeu) ---
    def _can_break(self, i, t):
        f = self.info[i]
        kids = [k for k in f["children"] if self.integ[k] != 0.0]
        if f["break_with_last"] and len(kids) == 1:
            self._add_damage(kids[0], 1000.0, t)
            ok = True
        else:
            ok = len(kids) == 0
        if f.get("timed"):
            ok = ok and t > f["timed"][0]
        return ok

    def _add_damage(self, i, dmg, t):
        if self.integ[i] <= 0.0:
            return
        f = self.info[i]
        m = f["mult"] * (2.0 if f.get("timed") and t >= f["timed"][0] else 1.0)   # _damageMultiplierWhenTime
        if self._can_break(i, t):
            self.integ[i] = max(0.0, self.integ[i] - dmg * m)
        else:
            self.integ[i] = max(0.0, self.integ[i] - min(dmg * m, self.integ[i] / 2.0))
        if self.integ[i] == 0.0:
            mo = self.mother.get(i)
            if mo is not None and self.info[mo]["break_with_last"] and all(self.integ[k] == 0.0 for k in self.info[mo]["children"]):
                self._add_damage(mo, 1000.0, t)
            if not np.isfinite(self.detach[i]):
                self.detach[i] = t + 0.1                  # Invoke("Detach", 0.1)

    def _compute(self, loop):
        rng = np.random.default_rng(7100 + loop)
        t0, x0, v0, js = [], [], [], []
        for j, (_, lo, hi) in enumerate(PIVOTS):     # tirs des 4 volcans
            t = 30.0 - hi + PRE                      # _lastLaunchTime = Time.time + (30 - max)
            t += rng.uniform(lo, hi)
            while t < sim.CYCLE:
                p, vs, d = _launch(j, t)
                t0.append(t); x0.append(p); v0.append(vs + d * rng.uniform(*SPEED)); js.append(j)
                t += rng.uniform(lo, hi)
        t0 = np.array(t0)
        n = len(t0)
        steps = int(LIFE / DT) + 1
        # vol libre jusqu'au trou noir (le sol est testé ensuite, morceau par morceau)
        X, hit, who, xh = _fly(t0, np.array(x0), np.array(v0), steps, r_bh=HOLE_R)
        th = np.where(hit >= 0, t0 + hit * DT, np.inf)
        who = np.where((hit >= 0) & (who == 0), 2, who)       # 2 = avalée par le trou noir (pas d'éclair)
        loc = np.zeros((n, 3)); frag = np.full(n, -1)
        nf = len(self.info)
        self.integ = np.array([max(0.0, f["integrity"] + rng.uniform(-f["rand"], f["rand"])) for f in self.info])
        self.mother = {k: i for i, f in enumerate(self.info) for k in f["children"]}
        self.detach = np.full(nf, np.inf)
        G = self.geo
        r = np.linalg.norm(X, axis=2)
        for i in np.argsort(t0):
            if G is None:
                break
            last = hit[i] if hit[i] >= 0 else steps - 1
            below = np.where(r[i, :last + 1] < BH_OUT)[0]
            if not len(below):
                continue
            cc, cand = None, None
            for s_ in range(max(int(below[0]) - 1, 0), last):
                if r[i, s_] >= BH_OUT and r[i, s_ + 1] >= BH_OUT:
                    continue
                ta, tb_ = t0[i] + s_ * DT, t0[i] + (s_ + 1) * DT
                o = _rot("bh", ta).T @ X[i, s_]; e = _rot("bh", tb_).T @ X[i, s_ + 1]
                mid = 0.5 * (o + e)
                if cc is None or np.linalg.norm(mid - cc) > 30.0:
                    cc = mid
                    rad = 60.0 + float(np.linalg.norm(e - o))
                    cand = np.where(((G["cen"] - cc) ** 2).sum(1) < (rad + G["rad"]) ** 2)[0]
                if not len(cand):
                    continue
                ok = cand[(G["tid"][cand] < 0) | (self.detach[np.maximum(G["tid"][cand], 0)] + 3.0 > ta)]
                if not len(ok):
                    continue
                h = _seg_hit(o, e, G["V0"][ok], G["E1"][ok], G["E2"][ok])
                if h is None:
                    continue
                u, k = h
                tt = ta + u * DT
                p = o + u * (e - o)
                th[i] = tt; who[i] = 0; loc[i] = p; hit[i] = s_
                X[i, s_ + 1:] = (_rot("bh", tt) @ p).astype(np.float32)
                f = int(G["tid"][ok[k]])
                frag[i] = f
                if f >= 0:
                    self._add_damage(f, rng.uniform(*DAMAGE), tt)
                break
        for i, f in enumerate(self.info):                       # morceau quantique : tombe au plus tard à 1080 s
            if f.get("timed") and not np.isfinite(self.detach[i]):
                self.detach[i] = f["timed"][1]
        for i in np.where((hit >= 0) & (who == 1))[0]:            # impacts sur la Lanterne
            k = int(round(th[i] / DT))
            loc[i] = _rot("lantern", th[i]).T @ (xh[i] - _lantern_rel(k))
        self.data = dict(t0=t0, j=np.array(js), X=X, hit=hit, who=who, th=th, loc=loc, frag=frag, detach=self.detach.copy())

    def frag_state(self, k, T):
        """Morceau k à l'instant T : None (en place), ("fall", distance vers le centre) ou
        ("wh", temps depuis l'entrée dans le trou noir)."""
        D = self.data
        if D is None or k >= len(D["detach"]):
            return None
        a = T - D["detach"][k]
        if not a > 0.0:
            return None
        ts, ss = self.prof[k]
        if a >= ts[-1]:
            return ("wh", a - ts[-1])
        return ("fall", float(np.interp(a, ts, ss)))

    def _ensure(self):
        loop = int(getattr(sim, "_SHIP_LOOP", 0))
        if self.loop != loop:
            self.loop, self.data = loop, None
            self._th = threading.Thread(target=self._compute, args=(loop,), daemon=True)
            self._th.start()
        return self.data

    def _at(self, i, t):
        """Position relative à Cravité de la roche i à l'instant t (interpolée)."""
        X = self.data["X"]
        f = max(0.0, (t - self.data["t0"][i]) / DT)
        s = min(int(f), X.shape[1] - 2); u = f - s
        return (1 - u) * X[i, s] + u * X[i, s + 1]

    def _flying(self, D, T, st):
        t0, th = D["t0"], D["th"]
        wall = getattr(st, "wall", -1.0)
        for i in np.where((t0 <= T) & (T < np.minimum(th, t0 + LIFE)))[0]:
            q = self._at(i, T)
            if wall is not None and wall > 0 and wall > np.linalg.norm(st.pos["bh"] + q):
                continue
            yield i, q, min(1.0, (t0[i] + LIFE - T) / 5.0)

    def rocks(self, T, st):
        """Roches en vol : (position monde, orientation 3x3, fondu, indice)."""
        D = self.data
        if D is None or "bh" not in st.pos or not (st.visible("bh") or st.visible("lantern")):
            return []
        out = []
        for i, q, fade in self._flying(D, T, st):
            t0 = D["t0"][i]
            R0 = _rot("lantern", t0) @ _PIV[D["j"][i]]           # MeteorLauncher au moment du tir
            R = sim.angle_axis(R0[:, 2], SPIN * (T - t0)) @ R0
            out.append((st.pos["bh"] + q, R, fade, i))
        return out

    def smoke(self, T, st):
        """Bouffées de fumée : (position, taille, alpha, angle, vignette, fondu)."""
        D = self.data
        if D is None or "bh" not in st.pos or not (st.visible("bh") or st.visible("lantern")):
            return []
        wax = _omega("bh"); wn = float(np.linalg.norm(wax)); wax = wax / wn
        t0 = D["t0"]; Pb = st.pos["bh"]
        out = []
        for i, _, fade in self._flying(D, T, st):
            k1 = int(math.floor((T - t0[i]) * SMOKE_RATE))
            k0 = max(0, int(math.ceil((T - SMOKE_LIFE - t0[i]) * SMOKE_RATE)))
            for k in range(k0, k1 + 1):
                te = t0[i] + k / SMOKE_RATE
                age = T - te
                a = age / SMOKE_LIFE
                if a >= 1.0:
                    continue
                q = sim.angle_axis(wax, wn * age) @ self._at(i, te)     # lâchée dans l'air qui tourne
                al = a / 0.028 if a < 0.028 else (1.0 - a) / (1.0 - 0.028)
                size = SMOKE_SIZE[0] + (SMOKE_SIZE[1] - SMOKE_SIZE[0]) * a
                ang = _hash(i, k) * 6.2832 + (SMOKE_SPIN[0] + (SMOKE_SPIN[1] - SMOKE_SPIN[0]) * _hash(k, i + 7)) * age
                out.append((Pb + q, size, al * fade, ang, float(int(_hash(k, i) * 16))))
        return out

    def particles(self, T, st, px=None):
        """Particules additives au format opc_launch : (pos, largeur, couleur, angle, dir, longueur,
        texture, vignette) : bouffée du volcan, éclair et gerbes d'impact, et la roche quand elle fait
        moins de 2 px (px(p) = pixels par mètre à la position p)."""
        D = self._ensure()
        if D is None or "bh" not in st.pos or not (st.visible("bh") or st.visible("lantern")):
            return []
        Pb = st.pos["bh"]
        head, imp = [], []
        t0, th = D["t0"], D["th"]

        # départ : bouffée de lave du volcan, 2,3 s avant la roche
        for i in np.where((t0 - PRE <= T) & (T < t0 + 0.6))[0]:
            a = (T - (t0[i] - PRE)) / (PRE + 0.6)
            p = Pb + D["X"][i, 0]
            e = math.sin(math.pi * a) ** 2
            imp.append((p, 40.0 + 50.0 * a, LAVA * 3.0 * e * GAIN, 0.0, np.zeros(3), 0.0, SAND, float(i % 16)))

        for p, R, fade, i in self.rocks(T, st):
            if px is not None:                       # roche de moins de 2 px : point incandescent
                k = min(1.0, max(0.0, (2.0 - ROCK_D * px(p)) / 1.0))
                if k > 0:
                    head.append((p, ROCK_W, GLOW * 0.6 * fade * k * GAIN, 0.0, np.zeros(3), 0.0, STAR, -1.0))

        for i in np.where((th <= T) & (T < th + max(FLASH, SPLASH)))[0]:
            if D["who"][i] == 2:
                continue
            k = "bh" if D["who"][i] == 0 else "lantern"
            if k not in st.pos:
                continue
            lo = D["loc"][i]
            n = st.rot[k] @ (lo / max(float(np.linalg.norm(lo)), 1.0))
            p0 = st.pos[k] + st.rot[k] @ lo
            a = T - th[i]
            e = min(1.0, a / 0.1) * math.exp(-3.0 * max(a - 0.1, 0.0))        # lumière d'impact
            imp.append((p0 + n * 20.0, 200.0, IMPACT * 0.3 * e * GAIN, 0.0, np.zeros(3), 0.0, STAR, -1.0))
            imp.append((p0 + n * 10.0, 50.0, GLOW * 1.5 * e * GAIN, 0.0, np.zeros(3), 0.0, STAR, -1.0))
            if a < SPLASH:
                f = a / SPLASH
                for wdt, sc in ((100.0, 1.0), (150.0, 0.6)):                   # lave et « jus » de lave
                    imp.append((p0 + n * (15.0 + 40.0 * f), wdt * (0.4 + 0.8 * f), LAVA * 2.5 * sc * (1 - f) ** 2 * GAIN,
                                _hash(i, wdt) * 6.28, np.zeros(3), 0.0, SAND, float(int(_hash(wdt, i) * 16))))
                e1 = np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0]); e1 /= np.linalg.norm(e1)
                e2 = np.cross(n, e1)
                for m in range(SHRAP_N):                                      # éclats
                    ang = 6.2832 * (m + _hash(i, m)) / SHRAP_N
                    dd = n + 0.8 * (math.cos(ang) * e1 + math.sin(ang) * e2)
                    dd /= np.linalg.norm(dd)
                    pp = p0 + dd * SHRAP_V * a * (1.0 - 0.3 * f)
                    imp.append((pp, 5.0, GLOW * 0.8 * (1 - f) * GAIN, 0.0, -dd, 25.0, STREAK, -1.0))
        return imp + head


METEORS = Meteors()
