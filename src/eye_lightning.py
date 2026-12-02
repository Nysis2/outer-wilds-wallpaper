"""Éclairs et symbole de l'Œil de l'univers (EyeLightningGenerator du jeu).

Dans le jeu (scène level2, SixthPlanet_Root/Effects_SixthPlanet) :
- trois générateurs LightningGenerator_EYE_Primary / Secondary / Tertiary, tous à
  (0, -250, 0) sous le centre du disque de nuages. EyeLightningGenerator hérite de
  CloudLightningGenerator (comme Léviathe, voir gd_lightning.py) mais :
    * départ : un point du cercle horizontal de rayon _radius = 250 m ;
    * branche : dernier point + (dernier point normalisé tourné de ±90° autour de la
      verticale) × _branchDistance -> les éclairs s'éloignent du centre en zigzag ;
- chaque éclair est une vraie lumière ponctuelle (blanc -> bleu-violet, intensité 3-7,
  portée 577-913 m) ; la caméra est en rendu différé et la passe DEFERRED du Cloud Wall
  marque les nuages « translucides » (GBuffer2.a = 0) avec une épaisseur
  GBuffer0.a = 30 × hauteur (saturée à 1). Vue d'au-dessus, une lumière sous les nuages
  passe donc à travers : taches vives qui scintillent, au cœur de la tempête ;
- Effects_EYE_Symbol (shader Eye of the Universe/Symbol, partie du proxy) : les
  « branches » du symbole de l'Œil, à la hauteur des éclairs (y = -250). Transparent,
  alpha = 0,25 × fondu de géométrie ; passe de base quasi noire (pas de soleil dans la
  scène), passe additive par lumière ponctuelle (diffus + spéculaire, × alpha).
  _GeomFadeDist = -25 : le fondu n'est non nul que là où le symbole est DERRIÈRE la
  géométrie déjà dessinée (les nuages) -> branches sombres vues à travers la tempête,
  qui s'allument avec les éclairs (« strange branches fan out from the planet into the
  storm », wiki). Interprétation : dans le jeu le proxy est dessiné par une caméra à part
  et lit la profondeur de la caméra principale ; ici on teste contre la profondeur du
  maillage (dep_tex) sans test de profondeur matériel.

Ici : deux passes après la passe opaque (dans render.py, à côté des éclairs de Léviathe) :
1. symbole, assombrissement (SrcAlpha, OneMinusSrcAlpha) directement dans col_tex ;
2. additif dans add_fbo : nuages (même albédo que mesh_port.frag mode 10) et symbole
   éclairés par les éclairs actifs, formules de la lumière différée du jeu.
Déterministe : à un instant T de la boucle correspond toujours la même image.
"""
import math, os
import numpy as np, moderngl
import ports_bind as pb
from gd_lightning import ANIMS, ucurve, gamma_to_linear

HERE = os.path.dirname(os.path.abspath(__file__))
LOOP = 1370.0                     # durée couverte par le tirage (s) ≥ sim.CYCLE
# 1 = fidèle au jeu ; 3 : écart voulu, les éclats restent visibles sur un fond d'écran où la
# lumière fixe est plus forte que dans le jeu (ports_bind.EYE_LIGHT_COL)
GAIN = float(os.environ.get("OW_EYE_LIGHTNING_GAIN", "3.0"))
GEN_POS = np.array([0.0, -250.0, 0.0])   # position locale des trois générateurs
RADIUS = 250.0                    # _radius
BRANCH_ANGLE = (-90.0, 90.0)      # _branchAngle (degrés)
INTENSITY = (3.0, 7.0)            # _lightIntensity
DURATION = (1.97, 3.17)           # _lightDuration
LRADIUS = (577.0, 913.0)          # _lightRadius (portée)
COLOR_KEYS = [(0.0, (1.0, 1.0, 1.0)), (1.0, (0.29411766, 0.32156864, 0.67450982))]   # _lightColor (gamma)
# Réglages propres à chaque générateur : _delay, _branches, _branchDistance, _branchDelay
GENS = [
    dict(name="Primary", delay=(0.133, 0.173), branches=(1.0, 3.0), dist=(17.0, 217.0), bdelay=(0.17, 1.13), seed=6101),
    dict(name="Secondary", delay=(0.77, 1.77), branches=(2.0, 4.0), dist=(117.0, 327.0), bdelay=(0.11, 1.73), seed=6102),
    dict(name="Tertiary", delay=(1.11, 2.33), branches=(3.0, 5.0), dist=(217.0, 377.0), bdelay=(0.11, 1.73), seed=6103),
]
MAXL = 24                         # 6 + 8 + 10 lumières au plus (réserves du jeu)
# Symbole : Effects_EYE_Symbol_mat
SYM_COLOR = (0.5475113, 0.5294118, 1.0)      # _Color (gamma)
SYM_ALPHA = 0.2509804                        # _Color.a
SYM_GEOM_FADE = -25.0                        # _GeomFadeDist (m)
SYM_CAM_FADE = 100.0                         # _CameraFadeDist (m)
# Désactivé par défaut : vu de biais, les « branches » sont des parois verticales de 818 m
# (le symbole n'apparaît en lignes que vu d'au-dessus) ; à travers les nuages elles faisaient
# des panneaux sombres et une « boîte » éclairée au centre, peu convaincants. OW_EYE_SYMBOL=1 pour essayer.
SYMBOL = os.environ.get("OW_EYE_SYMBOL", "0") == "1"


def _color(u):
    (t0, c0), (t1, c1) = COLOR_KEYS
    return np.array(c0) + (np.array(c1) - np.array(c0)) * (u - t0) / (t1 - t0)


def _rot_y(v, deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([c * v[0] + s * v[2], v[1], -s * v[0] + c * v[2]])


def _schedule(g):
    """CloudLightningGenerator.Update + EyeLightningGenerator rejoués sur la boucle."""
    rng = np.random.default_rng(g["seed"])
    pool = 2 * int(round(g["branches"][1]))
    out, alive = [], []
    last = None
    def spawn(t, p):
        nonlocal alive, last
        alive = [e for e in alive if e > t]
        if len(alive) >= pool: return                 # réserve vide : rien (et _last inchangé)
        f = dict(t0=t, pos=p + GEN_POS, col=_color(rng.uniform()), I=rng.uniform(*INTENSITY),
                 len=rng.uniform(*DURATION), R=rng.uniform(*LRADIUS), anim=int(rng.integers(0, len(ANIMS))))
        alive.append(t + f["len"]); out.append(f); last = p
    t = rng.uniform(*g["delay"])
    while t < LOOP:
        a = rng.uniform(0, 2 * math.pi)
        spawn(t, np.array([math.cos(a), 0.0, math.sin(a)]) * RADIUS)
        n = int(round(rng.uniform(*g["branches"])))
        t += rng.uniform(*g["bdelay"])
        for _ in range(n):
            if last is not None:
                d = last / max(np.linalg.norm(last), 1e-6)
                spawn(t, last + _rot_y(d, rng.uniform(*BRANCH_ANGLE)) * rng.uniform(*g["dist"]))
            t += rng.uniform(*g["bdelay"])
        t += rng.uniform(*g["delay"])
    return out


FLASHES = sorted((f for g in GENS for f in _schedule(g)), key=lambda f: f["t0"])
_T0 = np.array([f["t0"] for f in FLASHES])


def lights(T):
    """Éclairs actifs à l'instant T, repère de SixthPlanet_Root : (position, portée, couleur linéaire)."""
    out = []
    i1 = int(np.searchsorted(_T0, T, side="right"))
    i0 = int(np.searchsorted(_T0, T - DURATION[1], side="left"))
    for f in FLASHES[i0:i1]:
        age = T - f["t0"]
        if age < 0 or age > f["len"]: continue
        u = age / f["len"]
        a = ANIMS[f["anim"]]
        r = ucurve(a["radius"], u) * f["R"]
        inten = ucurve(a["inten"], u) * f["I"]
        if r <= 1.0 or inten <= 0.0: continue
        out.append((f["pos"], r, gamma_to_linear(f["col"] * inten)))   # lightsUseLinearIntensity = false
    return out[:MAXL]


class EyePass:
    """render(T, st, VP, add_fbo, col_tex, dep_tex, cam_dir, cam_back, cam_eye)."""

    def __init__(self, ctx, items, tex):
        self.ctx = ctx
        lib = open(os.path.join(HERE, "ports.glsl")).read()
        frag = "#version 330\n" + lib + open(os.path.join(HERE, "eye_lightning.frag")).read().split("\n", 1)[1]
        self.prog = ctx.program(vertex_shader=open(os.path.join(HERE, "eye_lightning.vert")).read(), fragment_shader=frag)
        self.cloud = self.sym = None
        import owscene
        for it in items:
            name = it.path.rsplit("/", 1)[-1]
            if name not in ("CloudLayer", "Effects_EYE_Symbol"): continue
            a = owscene.mesh_arrays(it.mesh)
            data = np.hstack([a["pos"], a["nrm"], a["uv0"]]).astype("f4")
            vao = ctx.vertex_array(self.prog, [(ctx.buffer(data.tobytes()), "3f 3f 2f", "pos", "nrm", "uv0")],
                                   ctx.buffer(a["idx0"].astype("u4").tobytes()), skip_errors=True)
            if name == "CloudLayer":
                b = pb.bind_opaque(it.mat)
                self.cloud = (vao, it.M, [tex(b["tex"][s][0], srgb=False) for s in ("tO1", "tO2", "tO3")], b)
            elif SYMBOL:
                self.sym = (vao, it.M)
        self._fbo_for = None

    def _col_fbo(self, col_tex):
        if self._fbo_for is not col_tex:
            self.col_fbo = self.ctx.framebuffer([col_tex]); self._fbo_for = col_tex
        return self.col_fbo

    def render(self, T, st, VP, add_fbo, col_tex, dep_tex, cam_dir, cam_back, cam_eye):
        if self.cloud is None: return 0
        ctx, p = self.ctx, self.prog
        Mb = st.models["eye"]
        s = float(st.scale.get("eye", 1.0))
        ls = lights(T)
        pos = np.zeros((MAXL, 4), "f4"); col = np.zeros((MAXL, 4), "f4")
        for i, (lp, r, c) in enumerate(ls):
            pos[i, :3] = (Mb @ np.array([*lp, 1.0]))[:3]; pos[i, 3] = r * s
            col[i, :3] = c * GAIN
        p["lPos"].write(pos.tobytes()); p["lCol"].write(col.tobytes()); p["nL"].value = len(ls)
        p["camDir"].value = tuple(cam_dir); p["camBack"].value = float(cam_back)
        p["camEye"].value = tuple(cam_eye)
        p["T"].value = float(T); p["scale"].value = s
        p["meshT"].value = 5
        dep_tex.use(5)
        ctx.disable(moderngl.DEPTH_TEST); ctx.disable(moderngl.CULL_FACE)
        ctx.enable(moderngl.BLEND)

        def draw(vao, M, kind):
            Mw = Mb @ M
            p["MVP"].write((VP @ Mw).T.astype("f4").tobytes()); p["M"].write(Mw.T.astype("f4").tobytes())
            p["kind"].value = kind
            vao.render()

        # 1. symbole : assombrit l'image (passe de base du jeu, sans soleil = noir × alpha)
        if self.sym is not None:
            p["symCol"].value = tuple(gamma_to_linear(np.array(SYM_COLOR)) * 0.96)
            p["symFade"].value = (SYM_ALPHA, SYM_GEOM_FADE * s, SYM_CAM_FADE * s)
            self._col_fbo(col_tex).use()
            ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE
            # col_tex est la cible : le shader ne lit que dep_tex (0 = rien de dessiné)
            draw(self.sym[0], self.sym[1], 1)
        # 2. éclairs : nuages et symbole, en additif
        if ls:
            add_fbo.use()
            ctx.blend_func = moderngl.ONE, moderngl.ONE
            vao, M, texs, b = self.cloud
            for unit, t in enumerate(texs): t.use(unit)
            p["tO1"].value, p["tO2"].value, p["tO3"].value = 0, 1, 2
            P = b["P"]
            p["P0"].value, p["P1"].value, p["P2"].value, p["P3"].value = (tuple(P[i]) for i in range(4))
            p["fadeR"].value = (P[4][3], P[5][3])
            p["cloudCol"].value = tuple(gamma_to_linear(np.array(b["C"][0][:3])))
            draw(vao, M, 0)
            if self.sym is not None: draw(self.sym[0], self.sym[1], 2)
        ctx.disable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        return len(ls)
