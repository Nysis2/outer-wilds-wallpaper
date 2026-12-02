"""Éclairs dans les nuages de Léviathe (CloudLightningGenerator du jeu).

Dans le jeu (voir ~/Documents/dev/outer-wilds-assets/specs/gd_lightning.md) :
- l'objet LightningGenerator_GD (au centre du DistantProxy de Léviathe) allume des
  lumières ponctuelles (Light Point) à 900 m du centre, juste SOUS la couche de nuages
  (rayon 949) ; un éclair puis 3 à 7 « branches » voisines, puis une pause ;
- la caméra est en rendu différé et le shader des nuages se marque « translucide »
  dans le G-buffer : ces lumières, vues d'en dessous, n'éclairent les nuages que par
  la transmission (pas de diffus). D'où les petites taches roses qui clignotent.

Ici : on redessine le maillage des nuages en additif (dans add_fbo, comme les
éruptions solaires), éclairé uniquement par les éclairs actifs, avec le même albédo et
la même formule de transmission que le jeu (shadeClouds de ports.glsl).
Tout est déterministe : à un instant T de la boucle correspond toujours la même image.
"""
import json, math, os
import numpy as np, moderngl
from PIL import Image
import ports_bind as pb

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies"))
LOOP = 1370.0                     # durée couverte par le tirage (s)
MAXL = 16                         # lumières envoyées au shader (le jeu en a 14 au plus)
GAIN = float(os.environ.get("OW_GD_LIGHTNING_GAIN", "1.0"))   # 1 = fidèle au jeu (réglage esthétique)

# --- Réglages sérialisés de LightningGenerator_GD (DistantProxy = scène, sauf le son) ---
ALTITUDE = 900.0
CLOUD_R = 950.0 * 0.99915         # CloudsTopLayer_GD : sphère géodésique de rayon 0,999 × 950
INTENSITY = (3.0, 7.0)
DURATION = (0.97, 2.17)
RADIUS = (217.0, 513.0)
DELAY = (0.3, 1.3)
BRANCHES = (3.0, 7.0)
BRANCH_DIST = (117.0, 311.0)
BRANCH_DELAY = (0.11, 0.73)
POOL = 14                         # RoundToInt(_branches.max) * 2
# Gradient _lightColor (couleurs gamma, mélange linéaire ; temps = ctime / 65535)
COLOR_KEYS = [(0.0, (0.784, 0.196, 0.196)), (21823 / 65535, (1.0, 0.498, 0.498)),
              (43646 / 65535, (1.0, 0.498, 0.718)), (64764 / 65535, (0.784, 0.208, 0.459)),
              (1.0, (1.0, 0.251, 0.576))]
INF = float("inf")
# _lightRandomAnimSettings : 3 jeux de courbes (temps, valeur, pente entrée, pente sortie)
ANIMS = [
    dict(radius=[(0.0, -0.0512, INF, INF), (0.0801, -0.0512, INF, INF), (0.105, 0.8247, INF, INF),
                 (0.168, -0.0512, INF, INF), (0.295, 0.8535, 0, 0), (0.375, 0.8535, 0, 0),
                 (0.415, 0.7535, INF, INF), (0.445, 0.8535, 0, 0), (0.475, 0.8535, 0, 0),
                 (0.65, 0.3488, INF, INF), (0.745, 0.8964, 0, 0), (0.88, 0.8964, 0, 0),
                 (0.93, 0.6488, INF, INF), (0.955, 0.9488, 0, 0), (1.0, 0.9488, 0, 0)],
         inten=[(0.0, 1.0, -3.0167, -2.1908), (0.3955, 0.2185, -1.9319, -0.4278), (1.0, 0.0, -0.3666, 0.0)]),
    dict(radius=[(0.0, 0.0, INF, INF), (0.045, 1.0, 18.5138, 0.0), (0.1893, 0.9094, INF, INF),
                 (0.3593, 0.6746, INF, INF), (0.5, 0.9, 0, 0), (0.7, 0.9, 0, 0), (0.75, 0.61, INF, INF),
                 (0.8056, 1.0, 0, 0), (1.0, 1.0, 0, 0)],
         inten=[(0.0, 1.0, -3.0167, -3.0167), (0.1679, 0.5218, -2.4390, 4.3395), (0.2286, 0.8254, 5.1964, -4.2677),
                (0.3338, 0.3096, -4.0825, 11.0800), (0.39, 0.786, 6.8755, -2.8588), (0.665, 0.123, -2.5425, -0.4679),
                (1.0, 0.0, -0.2534, -0.2534)]),
    dict(radius=[(0.0, 0.0, INF, INF), (0.195, 0.77, INF, INF), (0.295, 0.96, 0, 0), (0.485, 0.96, 0, 0),
                 (0.58, 0.72, INF, INF), (0.626, 1.0, 0, 0), (0.73, 0.82, INF, INF), (0.915, 1.0, INF, INF),
                 (1.0, 1.0, 0, 0)],
         inten=[(0.0, 1.0, -2.1889, -3.7649), (0.085, 0.681, -3.6705, 2.7175), (0.161, 0.896, 3.0620, -2.2970),
                (0.499, 0.187, -1.6769, -0.4787), (1.0, 0.0, -0.3279, 0.0)]),
]


def ucurve(keys, t):
    """AnimationCurve.Evaluate de Unity : Hermite, marche d'escalier si une pente est infinie."""
    if t <= keys[0][0]: return keys[0][1]
    if t >= keys[-1][0]: return keys[-1][1]
    for (t0, v0, _, o0), (t1, v1, i1, _) in zip(keys, keys[1:]):
        if t <= t1:
            if math.isinf(o0) or math.isinf(i1): return v0
            dt = t1 - t0; u = (t - t0) / dt
            h00 = 2*u**3 - 3*u**2 + 1; h10 = u**3 - 2*u**2 + u; h01 = -2*u**3 + 3*u**2; h11 = u**3 - u**2
            return h00 * v0 + h10 * dt * o0 + h01 * v1 + h11 * dt * i1
    return keys[-1][1]


def gamma_to_linear(x):
    """Mathf.GammaToLinearSpace (sRGB), prolongé au-delà de 1 comme Unity."""
    x = np.maximum(np.asarray(x, np.float64), 0.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _color(u):
    for (t0, c0), (t1, c1) in zip(COLOR_KEYS, COLOR_KEYS[1:]):
        if u <= t1:
            k = (u - t0) / (t1 - t0)
            return np.array(c0) + (np.array(c1) - np.array(c0)) * k
    return np.array(COLOR_KEYS[-1][1])


def _unit(rng):
    z = rng.uniform(-1, 1); ph = rng.uniform(0, 2 * math.pi)
    s = math.sqrt(1 - z * z)
    return np.array([s * math.cos(ph), z, s * math.sin(ph)])


def _schedule(seed=900):
    """CloudLightningGenerator.Update rejoué sur toute la boucle, graine fixe."""
    rng = np.random.default_rng(seed)
    out, alive = [], []          # alive : heures de fin des lumières empruntées à la réserve
    def spawn(t, d):
        nonlocal alive
        alive = [e for e in alive if e > t]
        if len(alive) >= POOL: return
        f = dict(t0=t, dir=d, col=_color(rng.uniform()), I=rng.uniform(*INTENSITY),
                 len=rng.uniform(*DURATION), R=rng.uniform(*RADIUS), anim=int(rng.integers(0, len(ANIMS))))
        alive.append(t + f["len"]); out.append(f)
    t = rng.uniform(*DELAY)
    while t < LOOP:
        last = _unit(rng)
        spawn(t, last)
        n = int(round(rng.uniform(*BRANCHES)))
        t += rng.uniform(*BRANCH_DELAY)
        for _ in range(n):
            v = _unit(rng)
            v = v - last * np.dot(v, last); v /= np.linalg.norm(v)          # ProjectOnPlane
            p = last * ALTITUDE + v * rng.uniform(*BRANCH_DIST)
            last = p / np.linalg.norm(p)
            spawn(t, last)
            t += rng.uniform(*BRANCH_DELAY)
        t += rng.uniform(*DELAY)
    return out


FLASHES = _schedule()
_T0 = np.array([f["t0"] for f in FLASHES])


def lights(T):
    """Lumières actives à l'instant T, dans le repère local du proxy (non agrandi) :
    liste de (position locale, portée, couleur linéaire × intensité)."""
    out = []
    i1 = int(np.searchsorted(_T0, T, side="right"))
    i0 = int(np.searchsorted(_T0, T - DURATION[1], side="left"))
    for f in FLASHES[i0:i1]:
        age = T - f["t0"]
        if age < 0 or age > f["len"]: continue
        u = age / f["len"]
        a = ANIMS[f["anim"]]
        rng_ = ucurve(a["radius"], u) * f["R"]
        inten = ucurve(a["inten"], u) * f["I"]
        if rng_ <= 1.0 or inten <= 0.0: continue
        # lightsUseLinearIntensity = false : couleur × intensité en gamma, puis en linéaire
        out.append((f["dir"] * ALTITUDE, rng_, gamma_to_linear(f["col"] * inten)))
    return out[:MAXL]


def _cloud_material():
    pre = json.load(open(os.path.join(ASSETS, "proxies.json")))
    def find(n):
        if isinstance(n, dict):
            if n.get("name") == "CloudsTopLayer_GD (1)": return n
            vals = n.values()
        elif isinstance(n, list): vals = n
        else: return None
        for v in vals:
            r = find(v)
            if r: return r
    n = find(pre["GiantsDeep_DistantProxy"] if "GiantsDeep_DistantProxy" in pre else pre)
    return n["mesh"], n["materials"][0]


class LightningPass:
    """Passe additive des éclairs de Léviathe.

    render(T, st, VP, target_fbo, col_tex, dep_tex, cam_dir, cam_back) dessine dans
    target_fbo (add_fbo de render.py, déjà effacé) en mélange ONE, ONE.
    col_tex/dep_tex : sorties de la passe 3D (alpha = maillage présent, profondeur tdepth)."""

    def __init__(self, ctx, tex_max=512):
        self.ctx = ctx
        lib = open(os.path.join(HERE, "ports.glsl")).read()
        frag = "#version 330\n" + lib + open(os.path.join(HERE, "gd_lightning.frag")).read().split("\n", 1)[1]
        self.prog = ctx.program(vertex_shader=open(os.path.join(HERE, "gd_lightning.vert")).read(), fragment_shader=frag)
        mesh, mat = _cloud_material()
        a = np.load(os.path.join(ASSETS, mesh))
        data = np.hstack([a["pos"], a["nrm"], a["uv0"]]).astype("f4")
        self.vao = ctx.vertex_array(self.prog, [(ctx.buffer(data.tobytes()), "3f 3f 2f", "pos", "nrm", "uv0")],
                                    ctx.buffer(a["idx0"].astype("u4").tobytes()), skip_errors=True)
        b = pb.bind_opaque(mat)
        self.M = np.diag([950.0, 950.0, 950.0, 1.0])
        self.tex = []
        p = self.prog
        for unit, name in enumerate(("tMain", "tO1", "tO2", "tO3", "tX1")):
            f, st = b["tex"][name]
            self.tex.append(self._load(f, tex_max))
            p[name].value = unit
            if "ST_" + name in p: p["ST_" + name].value = tuple(st)
        p["capParams"].value = tuple(b["P"][0])
        p["trans"].value = tuple(b["P"][1])
        p["meshCol"].value, p["meshT"].value = 5, 6

    def _load(self, f, tex_max):
        im = Image.open(os.path.join(ASSETS, f)).convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)
        k = tex_max / max(im.size)
        if k < 1:
            # canaux réduits séparément, comme render.load_pixels : sur du RGBA,
            # Pillow prémultiplie par l'alpha et noircit le RGB là où alpha = 0
            sz = (max(1, round(im.size[0] * k)), max(1, round(im.size[1] * k)))
            im = Image.merge("RGBA", [c.resize(sz, Image.LANCZOS) for c in im.split()])
        t = self.ctx.texture(im.size, 4, im.tobytes())
        t.build_mipmaps(); t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        return t

    def active(self, T, st):
        if not st.visible("gd"): return []
        wall = getattr(st, "wall", -1.0)
        if wall is not None and wall > 0 and wall > np.linalg.norm(st.pos["gd"]) - CLOUD_R * st.scale["gd"]:
            return []                                       # avalée par la supernova
        return lights(T)

    def render(self, T, st, VP, target_fbo, col_tex, dep_tex, cam_dir, cam_back, cam_eye=(0.0, 0.0, 0.0, 0.0)):
        ls = self.active(T, st)
        if not ls: return 0
        ctx, p = self.ctx, self.prog
        Mg = st.models["gd"]
        s = float(st.scale["gd"])
        pos = np.zeros((MAXL, 4), "f4"); col = np.zeros((MAXL, 4), "f4")
        for i, (lp, r, c) in enumerate(ls):
            pos[i, :3] = (Mg @ np.array([*lp, 1.0]))[:3]; pos[i, 3] = r * s     # portée agrandie comme l'astre
            col[i, :3] = c * GAIN
        p["lPos"].write(pos.tobytes()); p["lCol"].write(col.tobytes()); p["nL"].value = len(ls)
        M = Mg @ self.M
        p["MVP"].write((VP @ M).T.astype("f4").tobytes()); p["M"].write(M.T.astype("f4").tobytes())
        p["camDir"].value = tuple(cam_dir); p["camBack"].value = float(cam_back)
        if "camEye" in p: p["camEye"].value = tuple(cam_eye)
        p["T"].value = float(T)
        p["depthEps"].value = 0.02 * CLOUD_R * s
        for unit, t in enumerate(self.tex): t.use(unit)
        col_tex.use(5); dep_tex.use(6)
        target_fbo.use()
        ctx.disable(moderngl.DEPTH_TEST); ctx.disable(moderngl.CULL_FACE)
        ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.ONE, moderngl.ONE
        self.vao.render()
        ctx.disable(moderngl.BLEND)
        return len(ls)
