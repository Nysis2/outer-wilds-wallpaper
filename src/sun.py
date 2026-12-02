"""Le Soleil d'Outer Wilds sur la boucle : surface, éruptions, effondrement,
supernova. Valeurs extraites du jeu (SunController, SolarFlareEmitter,
SupernovaEffectController…), voir ~/Documents/dev/outer-wilds-assets/specs/sun_supernova.md.

Tout est déterministe : à un instant T de la boucle correspond toujours la même image.
"""
import json, math, os
import numpy as np
from sim import curve, smoothstep, TAU

ASSETS = os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies"))
SUN_DIR = os.path.join(ASSETS, "extra", "sun")


def _load():
    with open(os.path.join(SUN_DIR, "sun_curves.json")) as f:
        c = json.load(f)
    with open(os.path.join(SUN_DIR, "surface_materials.json")) as f:
        m = {v["name"]: v for v in json.load(f).values()}
    return c, m


CURVES, MATS = _load()


def srgb_to_linear(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def gradient(keys, t):
    """Gradient de Unity (couleurs gamma, mélange linéaire entre les clés), rendu en linéaire."""
    if t <= keys[0][0]: c = keys[0][1]
    elif t >= keys[-1][0]: c = keys[-1][1]
    else:
        for (t0, c0), (t1, c1) in zip(keys, keys[1:]):
            if t <= t1:
                u = (t - t0) / (t1 - t0)
                c = [a + (b - a) * u for a, b in zip(c0, c1)]
                break
    return srgb_to_linear(c[:3])


def hcurve(keys, t):
    return curve([tuple(k) for k in keys], t)


def piecewise(keys, t):
    """Courbe linéaire par morceaux [(t, v), ...]."""
    if t <= keys[0][0]: return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1: return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return keys[-1][1]


PARAMS = ("_Color", "_WaveScaleMain", "_WaveMovementMain", "_WaveScaleMacro", "_WaveMovementMacro",
          "_WaveScaleSunspot", "_WaveMovementSunspot")


def mat_lerp(a, b, u):
    """Material.Lerp : couleurs et nombres interpolés, textures de a."""
    A, B = MATS[a], MATS[b]
    out = {k: np.array(A["colors"][k]) + (np.array(B["colors"][k]) - np.array(A["colors"][k])) * u for k in PARAMS}
    out["_ColorTime"] = A["floats"]["_ColorTime"] + (B["floats"]["_ColorTime"] - A["floats"]["_ColorTime"]) * u
    return out


# ---------- Éruptions solaires (SolarFlareEmitter) ----------
FL = CURVES["flareEmitter"]
FLARE_TYPES = ("streamer", "loop", "dome")


def _flare_schedule():
    """Toutes les éruptions de la boucle, tirées une fois avec une graine fixe."""
    rng = np.random.default_rng(1320)
    out, alive = [], {k: [] for k in FLARE_TYPES}
    pool = FL["pool"]
    t = 0.0
    freq = [tuple(k) for k in FL["frequencyScale_minutes"]]
    while t < 1330.0:
        t += rng.uniform(FL["minTimeBetween"], FL["maxTimeBetween"]) / curve(freq, t / 60.0)
        z = rng.uniform(-1, 1); ph = rng.uniform(0, TAU)
        d = np.array([math.sqrt(1 - z * z) * math.cos(ph), z, math.sqrt(1 - z * z) * math.sin(ph)])
        n_str = int(rng.integers(FL["streamersPerFlare"][0], FL["streamersPerFlare"][1] + 1))
        for kind in ["dome", "loop"] + ["streamer"] * n_str:
            alive[kind] = [s for s in alive[kind] if s > t - FL["lifeLength"]]
            spin = rng.uniform(0, TAU)
            if len(alive[kind]) >= pool[kind]:
                continue                                  # réserve pleine : rien ne sort
            alive[kind].append(t)
            out.append((t, FLARE_TYPES.index(kind), d, spin))
    return out


FLARES = _flare_schedule()
FLARE_T = np.array([f[0] for f in FLARES])


def flare_basis(d, spin):
    """Repère du maillage : +Y = normale du Soleil au point d'éruption."""
    up = d / np.linalg.norm(d)
    a = np.array([1.0, 0, 0]) if abs(up[0]) < 0.9 else np.array([0.0, 0, 1])
    x = np.cross(up, a); x /= np.linalg.norm(x)
    z = np.cross(x, up)
    c, s = math.cos(spin), math.sin(spin)
    x, z = c * x + s * z, -s * x + c * z
    return np.stack([x, up, z], 1)


FLARE_BASIS = [flare_basis(d, spin) for _, _, d, spin in FLARES]   # ne change jamais : calculé une fois


# ---------- Nuage bleu de la supernova (2 systèmes de particules) ----------
NEB = CURVES["nebulae"]


def _nebula_particles():
    rng = np.random.default_rng(1330)
    parts = []
    size_curve = [tuple(k) for k in NEB["slow"]["size_over_life"]]
    for name in ("slow", "fast"):
        s = NEB[name]
        lst = []
        for _, (cmin, cmax), cycles, interval in s["bursts"]:
            for k in range(cycles):
                for _ in range(int(rng.integers(cmin, cmax + 1))):
                    lst.append(k * interval)
        lst.sort()
        lst = lst[:s["max"]]                                   # 128 au plus en même temps
        for te in lst:
            z = rng.uniform(-1, 1); ph = rng.uniform(0, TAU)
            d = np.array([math.sqrt(1 - z * z) * math.cos(ph), z, math.sqrt(1 - z * z) * math.sin(ph)])
            parts.append(dict(te=te, life=rng.uniform(*s["lifetime"]), v0=s["speed0"], dir=d,
                              size0=rng.uniform(*s["size0"]), rot=rng.uniform(0, TAU),
                              spin=math.radians(rng.uniform(-5, 5)), frame=int(rng.integers(0, 16)),
                              alpha=s["alpha_over_life"]))
    return parts, size_curve


NEB_PARTS, NEB_SIZE = _nebula_particles()


class SunState:
    def __init__(self, T):
        lp = CURVES["progression"]
        m = T / 60.0
        self.T = T
        self.p = p = min(max((m - lp["start_min"]) / (lp["end_min"] - lp["start_min"]), 0.0), 1.0)
        u = min(max((m - lp["scale_start_min"]) / (lp["scale_end_min"] - lp["scale_start_min"]), 0.0), 1.0)
        scale = 1 + (lp["end_scale"] - 1) * u * u * (3 - 2 * u)
        self.ct = ct = min(max((T - 1320.0) / 10.0, 0.0), 1.0) if T >= 1320 else 0.0
        self.ts = ts = T - 1330.0
        self.exploded = ts >= 0
        if T >= 1320:
            scale = 2 + (0.1 - 2) * ct * ct
        self.R = 2000.0 * scale

        # Matériau de la surface
        if T < 1320:
            mat = mat_lerp("Terrain_SUN_SurfaceStart_mat", "Terrain_SUN_SurfaceEnd_mat", p); ramp = 0
        elif ct <= 0.1:
            mat = mat_lerp("Terrain_SUN_SurfaceEnd_mat", "Terrain_SUN_SurfaceCollapseTransition_mat", ct / 0.1); ramp = 0
        else:
            mat = mat_lerp("Terrain_SUN_SurfaceCollapseStart_mat", "Terrain_SUN_SurfaceCollapseEnd_mat", (ct - 0.1) / 0.9); ramp = 1
        self.mat, self.ramp = mat, ramp

        # Bord de l'atmosphère
        if T < 1320:
            self.sky = gradient(CURVES["atmosphereColor"], p)
        else:
            self.sky = gradient(CURVES["collapseAtmosphereColor"], ct)
        if self.exploded: self.sky = np.zeros(3)

        # Lumière du Soleil sur les planètes
        L = CURVES["light"]
        if T < 1320:
            self.light_col = gradient(CURVES["lightColor"], p) * (L["start_intensity"] + (L["end_intensity"] - L["start_intensity"]) * p)
        elif not self.exploded:
            self.light_col = gradient(CURVES["lightColor"], 1.0) * 0.5 * (1 - ct)
        else:
            self.light_col = np.zeros(3)
        self.blast = np.array(L["blast_color"])
        self.flash = 2.0 * hcurve(CURVES["lightFlareCurve"], ts / 5.0) if 0 <= ts <= 5 else 0.0

        # Supernova
        if self.exploded:
            self.wall = hcurve(CURVES["supernovaScale"], ts)
            self.wall_a = max(hcurve(CURVES["supernovaAlpha"], ts), 0.0) if ts < 45 else 0.0
            x = min(ts / CURVES["shockwaveLength"], 1.0)
            self.shock = 0.5 * hcurve(CURVES["shockwaveScale_diameter"], x)
            self.shock_a = max(hcurve(CURVES["shockwaveAlpha"], x), 0.0) if ts < 10 else 0.0
        else:
            self.wall = self.wall_a = self.shock = self.shock_a = 0.0

        self.flare_tint = gradient(CURVES["solarFlareTint"], p)

    def light_on(self, dist):
        """Lumière reçue par un astre à cette distance du Soleil (couleur linéaire × intensité)."""
        if not self.exploded:
            return self.light_col
        near = 1 - min(max((dist - self.wall) / 10000.0, 0.0), 1.0)
        return self.blast * (self.flash + 4 * min(max(self.ts / 5, 0.0), 1.0) * near * near)

    def flares(self):
        """Éruptions visibles : (type, matrice 4×4, âge 0..1)."""
        if self.exploded: return []
        T = self.T
        i0 = np.searchsorted(FLARE_T, T - FL["lifeLength"])
        i1 = np.searchsorted(FLARE_T, T)
        out = []
        for (t0, kind, d, spin), B in zip(FLARES[i0:i1], FLARE_BASIS[i0:i1]):
            age = (T - t0) / FL["lifeLength"]
            name = FLARE_TYPES[kind]
            sf = np.array(CURVES["flares"][name]["scaleFactor"])
            s = sf * (FL["startScale"] + (FL["endScale"] - FL["startScale"]) * age) * self.R
            M = np.eye(4)
            M[:3, :3] = B * s[None, :]
            M[:3, 3] = d * self.R
            out.append((kind, M, age))
        return out

    def flare_params(self, kind, age):
        f = CURVES["flares"][FLARE_TYPES[kind]]
        a = hcurve(f["alpha"], age)
        mc = f["maskCutoff"]
        cut = 0.0 if not isinstance(mc, list) else (mc[0][1] if age < mc[0][0] else hcurve(mc, age))
        col = np.array(f["color_linear"])
        return col[:3] * self.flare_tint, col[3] * max(a, 0.0), cut, f["uvScroll"]

    def nebula(self):
        """Particules du nuage : (position, taille, angle, vignette, alpha)."""
        if not self.exploded: return []
        out = []
        for q in NEB_PARTS:
            age = self.ts - q["te"]
            if age <= 0 or age >= q["life"]: continue
            u = age / q["life"]
            a = piecewise(q["alpha"], u)
            if a <= 0.002: continue
            dist = q["v0"] * q["life"] * (u - u * u / 2)
            out.append((q["dir"] * dist, q["size0"] * curve(NEB_SIZE, u), q["rot"] + q["spin"] * age, q["frame"], a, u))
        return out
