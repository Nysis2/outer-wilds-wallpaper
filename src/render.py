"""Moteur de rendu : modèles du jeu (passe 3D) + composition (Soleil, ciel, effets).

Utilisable hors écran (contexte EGL autonome) ou dans une GLArea GTK (fond d'écran).
"""
import math, os, numpy as np, moderngl
from PIL import Image
import owscene, sim, camera
import lantern_meteors
import ports_bind as pb      # matériaux du jeu portés (shaders décompilés)

HERE = os.path.dirname(os.path.abspath(__file__))
DEPTH_RANGE = 140000.0      # profondeur couverte par la caméra (m)
CAM_BACK = 70000.0          # recul de la caméra derrière le Soleil

# Éléments ignorés : astres placés à part, effets refaits dans la composition
SKIP_PATH = ("/Moon_Pivot/", "/OrbitalProbeCannon_Pivot/", "/SandColumnRoot/", "/VolcanicMoon_Pivot/")
# Œil : tunnel du vortex et fond noir (BlackStop) sous le disque, vus seulement de l'intérieur dans le
# jeu (Cull Back, normales vers l'intérieur, éclairés par les seules lampes du conduit) ; de dehors,
# notre lumière de remplacement en faisait un « tube » bleuté sous l'Œil (nico, 05/11)
SKIP_PATH += ("/CloudLayer_VortexTunnel", "/Effects_EYE_BlackStop")
# Trou noir de Cravité : la boule noire du DistantProxy (Unlit/Color, 39 m) est remplacée par le vrai
# effet du jeu (shader Singularity : lentille + disque noir), dessiné dans composite.frag
SKIP_PATH += ("/Proxy_BH/BlackHoleRenderer",)
# (Œil de l'univers : le symbole transparent sous les nuages n'est pas porté)
SKIP_SHADER = ("Supernova", "Singularity", "Eye of the Universe/Symbol")

MODES = {"standard": 0, "vcblend": 1, "geode": 2, "clouds": 3, "lava": 4, "comet": 5, "glacier": 6, "unlit": 7}


AMBIENT = float(os.environ.get("OW_AMBIENT", "0.012"))   # écart volontaire (demande de nico) : faces de nuit visibles
TEX_MAX = int(os.environ.get("OW_TEXMAX", "1024"))   # 1024 : net en zoom (512 = flou), ~+280 Mo par écran
BLOOM_THRESHOLD, BLOOM_KNEE, BLOOM_INTENSITY = 1.1, 1.1, 0.5
NEB_EMIS = (0.296, 0.917, 2.401)          # Effects_SUN_SupernovaNebulae_mat (_EmissionColor)
NEB_ALB = (0.58, 0.963, 1.489)            # (_Color)
SAMPLERS = pb.SAMPLERS
INTS = {"mode", "hasBump", "hasEmisMap", "vcAlbedo", "nOverlays"}


def material_mode(m):
    sh = (m or {}).get("shader") or ""
    if "Vertex Color" in sh: return "vcblend"
    if "Geode" in sh: return "geode"
    if "Cloud Layer" in sh: return "clouds"
    if "Lava Sphere" in sh: return "lava"
    if "Comet/Proxy" in sh: return "comet"
    if "Angle+Altitude" in sh: return "glacier"
    if sh.startswith("Unlit"): return "unlit"
    return "standard"


def read_composite():
    """composite.frag + le ciel du jeu (starfield.glsl) inséré avant stars()."""
    src = read("composite.frag")
    return src.replace("vec3 stars(vec2 gp) {", read("starfield.glsl") + "\nvec3 stars(vec2 gp) {", 1)


FS_VERT = "#version 330\nin vec2 p; out vec2 v_uv; void main(){ v_uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0, 1); }"
MARGIN = 256          # bande invisible de chaque côté : le halo traverse la jonction des écrans
# Suréchantillonnage : tout est calculé à SS fois la résolution de l'écran (en largeur
# et en hauteur), puis moyenné. Sans lui, les petits détails (branches de Sombronces,
# lance-sondes, fragments de Cravité) tombent entre les pixels et scintillent en bougeant.
# Vaisseau : vraie taille ~15 m, soit ~1 px en vue d'ensemble -> agrandi ; vraie taille en zoom
SHIP_FLAME_IDX = {name: i for i, (name, _) in enumerate(sim.SHIP_THRUSTERS)}
SHIP_SCALE = float(os.environ.get("OW_SHIP_SCALE", "10") or 10)
SHIP_LEN = 15.0             # longueur du vaisseau (m)
SHIP_MIN_PX = 6.0           # taille minimale du vaisseau à l'écran (pixels)
# Réglage possible (métal, albédo) ; (1,1) = jeu. La coque est 100 % métal dans le jeu, qui y reflète
# l'environnement ; sans reflets ici elle peut paraître sombre. Testé le 08/11 : peu de
# différence, la « lumière bizarre » était la fausse flamme (remplacée par les vraies)
SHIP_MAT = tuple(float(x) for x in os.environ.get("OW_SHIP_MAT", "1,1").split(","))
SS = max(1, int(os.environ.get("OW_SS", "3") or 3))   # 3 : papillotement ÷3 à ÷4 (mesuré le 08/11), ~1,3 Go de carte graphique par écran
SUN_TEX = "extra/sun/textures/"


def post_shaders():
    parts = read("post.glsl").split("// ---- ")[1:]
    return {p.split(" ", 1)[0]: p.split("\n", 1)[1] for p in parts}


def read(name):
    return open(os.path.join(HERE, name)).read()


_PIXELS = {}     # images décodées, partagées entre les écrans pendant le chargement


def load_pixels(f, cap=True):
    """Image décodée et réduite (taille, octets RGBA). Gardée en mémoire pour que
    le 2e écran ne refasse pas ce travail (~4 s) ; forget_pixels() la libère."""
    key = (f, cap)
    if key not in _PIXELS:
        base = os.path.join(owscene.ASSETS, "..", "shaders") if f.startswith("fog_lut") else owscene.ASSETS
        im = Image.open(os.path.join(base, f)).convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)
        # Vue d'ensemble : les astres font ~200 px, 512 suffirait ; en zoom une
        # planète remplit l'écran, d'où TEX_MAX = 1024.
        k = TEX_MAX / max(im.size) if cap else 1.0
        if k < 1:
            # Canaux réduits séparément : sur du RGBA, Pillow prémultiplie par
            # l'alpha et noircit le RGB là où alpha = 0. Or dans le jeu l'alpha
            # porte souvent une donnée (masque, lissage), pas une transparence.
            sz = (max(1, round(im.size[0] * k)), max(1, round(im.size[1] * k)))
            im = Image.merge("RGBA", [c.resize(sz, Image.LANCZOS) for c in im.split()])
        _PIXELS[key] = (im.size, im.tobytes())
    return _PIXELS[key]


def forget_pixels():
    _PIXELS.clear()


EYE_BLEND = 0.5      # blendWidth du profil de post-traitement de la caméra du joueur


class Renderer:
    def __init__(self, ctx, width, height, panel_x=0.0, total_w=None, ss=None):
        self.ctx = ctx
        self.appear = 1.0          # fondu d'apparition imposé par wallpaper.py (reprise en cours de boucle)
        self.ss = s = ss or SS
        total_w = total_w or width
        self.out_w, self.out_h = width, height
        self.margin = MARGIN if total_w > width else 0           # en pixels de l'écran
        self.nw, self.nh = width + 2 * self.margin, height       # image moyennée (avec les marges)
        # tailles internes (suréchantillonnées) : tout le moteur travaille dans ces pixels-là
        self.total_w = total_w * s
        self.w, self.h = self.nw * s, self.nh * s
        self.panel_x = (panel_x - self.margin) * s
        self.white = ctx.texture((1, 1), 4, bytes([255, 255, 255, 255]))
        self.flat = ctx.texture((1, 1), 4, bytes([128, 128, 255, 255]))
        self.textures = {}
        self.cam = camera.overview()
        lib = read("ports.glsl")
        def frag(n): return "#version 330\n" + lib + read(n).split("\n", 1)[1]
        self.mesh_prog = ctx.program(vertex_shader=read("mesh_port.vert"), fragment_shader=frag("mesh_port.frag"))
        self.shell_prog = ctx.program(vertex_shader=read("shell_port.vert"), fragment_shader=frag("shell_port.frag"))
        self.shells = []
        self.comp_prog = ctx.program(vertex_shader=FS_VERT, fragment_shader=read_composite())
        tri = ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], "f4").tobytes())
        self.quad = ctx.vertex_array(self.comp_prog, [(tri, "2f", "p")])
        ps = post_shaders()
        self.down_prog = ctx.program(vertex_shader=FS_VERT, fragment_shader=ps["BLOOM_DOWN"])
        self.up_prog = ctx.program(vertex_shader=FS_VERT, fragment_shader=ps["BLOOM_UP"])
        self.final_prog = ctx.program(vertex_shader=FS_VERT, fragment_shader=ps["FINAL"])
        self.down_quad = ctx.vertex_array(self.down_prog, [(tri, "2f", "p")])
        self.up_quad = ctx.vertex_array(self.up_prog, [(tri, "2f", "p")])
        self.final_quad = ctx.vertex_array(self.final_prog, [(tri, "2f", "p")])
        self.resolve_prog = ctx.program(vertex_shader=FS_VERT, fragment_shader=ps["RESOLVE"].replace("SS_N", str(self.ss)))
        self.resolve_quad = ctx.vertex_array(self.resolve_prog, [(tri, "2f", "p")])
        # Éruptions solaires (vrais maillages) et nuage de la supernova
        self.flare_prog = ctx.program(vertex_shader=read("flare.vert"), fragment_shader=read("flare.frag"))
        self.flare_vao = []
        for name in ("SolarFlareStreamer_0_5027", "SolarFlareLoop_0_4767", "SolarFlareDome_0_4533"):
            a = np.load(os.path.join(owscene.ASSETS, "extra/sun/meshes", name + ".npz"))
            data = np.hstack([a["pos"], a["nrm"], a["uv0"], a["col"]]).astype("f4")   # (flare.vert divise par 255)
            self.flare_vao.append(ctx.vertex_array(self.flare_prog, [(ctx.buffer(data.tobytes()), "3f 3f 2f 4f", "pos", "nrm", "uv0", "col")],
                                                   ctx.buffer(a["idx0"].astype("u4").tobytes())))
        # Halo de la balise du satellite (particule additive du jeu, voir sim.SAT_BEACON_*)
        self.beacon_prog = ctx.program(
            vertex_shader="#version 330\nuniform vec4 rect; in vec2 p; out vec2 uv;"
                          "void main(){ uv = p * 0.5 + 0.5; gl_Position = vec4(rect.xy + p * rect.zw, 0, 1); }",
            fragment_shader="#version 330\nuniform sampler2D tex; uniform vec3 color; uniform float alpha;"
                            "in vec2 uv; out vec4 o; void main(){ vec3 c = texture(tex, uv).rgb * color * alpha; o = vec4(c, 0); }")
        self.beacon_vao = ctx.vertex_array(self.beacon_prog, [(ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes()), "2f", "p")])
        self.beacon_tex = self.tex("extra/sat/Effects_SPA_Star_d.png", repeat=False)
        # masque des paupières (clignement au saut de la Lune quantique) ; sans lui : fondu au noir
        eyes = "extra/eyes/VFX_Eyes_d.png"
        self.eye_mask = self.tex(eyes, srgb=False, repeat=False) if os.path.exists(os.path.join(owscene.ASSETS, eyes)) else self.white
        self.flare_masks = [self.tex(SUN_TEX + "Effects_SUN_SolarFlareStreamerMask_d_3076.png", srgb=False),
                            self.tex(SUN_TEX + "Effects_SUN_SolarFlareLoopMask_d_3359.png", srgb=False), None]
        self.flare_noise = self.tex(SUN_TEX + "Effects_SUN_SolarFlareNoise_d_2228.png", srgb=False)
        self.neb_prog = ctx.program(vertex_shader=read("neb.vert"), fragment_shader=read("neb.frag"))
        self.neb_ibuf = ctx.buffer(reserve=256 * 32, dynamic=True)
        corners = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
        self.neb_vao = ctx.vertex_array(self.neb_prog, [(corners, "2f", "corner"), (self.neb_ibuf, "4f 4f/i", "inst0", "inst1")])
        import gd_lightning
        self.gd_lightning = gd_lightning.LightningPass(ctx, TEX_MAX)   # éclairs sous les nuages de Léviathe
        import opc_launch
        self.opc_fx = opc_launch.LaunchPass(ctx, self.tex)              # tir du lance-sondes
        self.meteor_fx = opc_launch.LaunchPass(ctx, self.tex)           # roches de la Lanterne (même moteur)
        self.neb_atlas = self.tex(SUN_TEX + "Effects_Eye_StarSplatter_d_220.png", srgb=False, cap=False)
        # Textures du Soleil (rampes de couleur en sRGB, cartes de hauteur en données)
        self.sun_tex = dict(
            rampA=self.tex(SUN_TEX + "Effects_SUN_ColorOverTime_d_2301.png", repeat=False),
            rampB=self.tex(SUN_TEX + "Effects_SUN_SupernovaCollapseStart_d_2259.png", repeat=False),
            rampSN=self.tex(SUN_TEX + "Effects_SUN_Supernova_d_3304.png", repeat=False),
            hMain=self.tex(SUN_TEX + "OceanHeightmap_OLD_2134.png", srgb=False),
            hSpot=self.tex(SUN_TEX + "Terrain_SUN_HeightmapSunspots_d_1611.png", srgb=False),
            shockTex=self.tex(SUN_TEX + "Effects_SUN_Shockwave_d_3352.png"),
            shockLayerTex=self.tex(SUN_TEX + "ShockLayer_Space_h_2518.png", srgb=False))
        self.meshes = {}
        self.sail_clip = owscene.sail_clip()
        self.items = []
        import copy
        loaded = owscene.load_items()
        for it in [i for i in loaded if i.body in ("barrel", "muzzle")]:
            f = copy.copy(it); f.body = "f" + it.body        # mêmes morceaux, encore sur le canon (sim.OPC_SHOT)
            loaded.append(f)
        for it in loaded:
            if any(s in it.path for s in SKIP_PATH): continue
            if it.mat and any(s in (it.mat["shader"] or "") for s in SKIP_SHADER): continue
            if it.body in ("sun",): continue
            # ampoules de l'Inconnu : points blancs qui scintillent à cette taille (nico, 29/10)
            if it.body in ("stranger", "ring") and it.mat and "LightBulb" in it.mat["name"]: continue
            if it.mat and pb.bind_shell(it.mat):          # atmosphères, brouillards, queues de l'Intrus…
                v = self._svao(it)
                if v is not None: self.shells.append((it, v, pb.bind_shell(it.mat)))
                continue
            vao = self._vao(it)
            if vao is None: continue
            self.items.append((it, vao, pb.material_mode((it.mat or {}).get("shader") or "") or "standard"))
        import eye_lightning                       # éclairs et symbole de l'Œil de l'univers
        self.eye_fx = eye_lightning.EyePass(ctx, [i for i in loaded if i.body == "eye"], self.tex)
        self._mats, self._last_mat = {}, None
        for it, vao, mode in self.items:
            self._prepare_material(it.mat, mode)
        self.items.sort(key=lambda x: (x[2], id(x[0].mat)))   # moins de changements de matériau
        # Rayon englobant de chaque astre (repère de l'astre) : on saute ceux qui sont hors de cet écran
        self.body_rad = {}
        for it, *_ in self.items + self.shells:
            a = owscene.mesh_arrays(it.mesh)["aabb"]
            c = (it.M @ np.array([*a[:3], 1.0]))[:3]
            r = np.linalg.norm(c) + np.linalg.norm(np.abs(it.M[:3, :3]) @ a[3:6])
            self.body_rad[it.body] = max(self.body_rad.get(it.body, 0.0), float(r))
        # Rayon des parties solides (sans atmosphères ni queues) : cadrage du zoom (camera.py)
        self.core_rad = {}
        for it, *_ in self.items:
            a = owscene.mesh_arrays(it.mesh)["aabb"]
            ext = np.abs(it.M[:3, :3]) @ a[3:6]
            c = (it.M @ np.array([*a[:3], 1.0]))[:3]
            r = float(np.linalg.norm(c) + ext.max())
            self.core_rad[it.body] = max(self.core_rad.get(it.body, 0.0), r)
        # Roches de la Lanterne : vrai maillage du jeu (Prefab_VM_MoltenMeteor, voir lantern_meteors)
        self.rock_item = self.rock_vao = None
        try:
            import json
            mj = json.load(open(os.path.join(owscene.ASSETS, "meteor.json")))
            rk = [n for n in mj["children"] if n["name"] == "Meteor_Whole"][0]
            self.rock_item = owscene.Item("meteor", "Prefab_VM_MoltenMeteor/Meteor_Whole", rk["mesh"], 0, rk["materials"][0], np.eye(4))
            self.rock_vao = self._vao(self.rock_item)
            self._prepare_material(self.rock_item.mat, "standard")
        except (OSError, KeyError, IndexError) as e:
            print("roches de la Lanterne : maillage absent (export_meteor.py)", e)
        import meteor_fx
        self.smoke_fx = meteor_fx.SmokePass(ctx, self.tex)
        self._comp_names = set(self.comp_prog)
        # Ciel du jeu : 8685 étoiles dont l'heure de mort est fixée par le jeu
        import stars_gpu
        self.sky = stars_gpu.build(int(self.total_w), int(self.h), elev=sim.ELEV, hfov_deg=200.0)
        self.sky_tex = stars_gpu.upload(ctx, self.sky)
        self._stars_gpu = stars_gpu
        for unit, name in enumerate(SAMPLERS):
            if name in self.mesh_prog: self.mesh_prog[name].value = unit
        self._groups()
        self._targets()
        owscene._cache.clear()        # les maillages sont sur la carte graphique, inutile de les garder

    # ---------- ressources ----------
    def _targets(self):
        ctx = self.ctx
        self.col_tex = ctx.texture((self.w, self.h), 4, dtype="f2")
        self.dep_tex = ctx.texture((self.w, self.h), 1, dtype="f4")
        self.zbuf = ctx.depth_renderbuffer((self.w, self.h))
        self.fbo = ctx.framebuffer([self.col_tex, self.dep_tex], self.zbuf)
        self.fbo_shell = ctx.framebuffer([self.col_tex], self.zbuf)
        # Sphères de sable des Jumelles (dessinées dans composite.frag) : écrites aussi dans le
        # tampon de profondeur, sinon les atmosphères passent par-dessus le sable et, à
        # contre-jour, on y voyait la silhouette du relief (nico, 29/10)
        self.fbo_depth = ctx.framebuffer(depth_attachment=self.zbuf)
        self.sand_prog = ctx.program(
            vertex_shader="#version 330\nin vec3 p; uniform mat4 MVP; void main() { gl_Position = MVP * vec4(p, 1.0); }",
            fragment_shader="#version 330\nvoid main() {}")
        la, lo = np.meshgrid(np.linspace(0, math.pi, 33), np.linspace(0, 2 * math.pi, 65), indexing="ij")
        v = np.stack([np.sin(la) * np.cos(lo), np.cos(la), np.sin(la) * np.sin(lo)], -1).reshape(-1, 3)
        q = []
        for i in range(32):
            for j in range(64):
                a, b, c, d = i * 65 + j, i * 65 + j + 1, (i + 1) * 65 + j, (i + 1) * 65 + j + 1
                q += [a, c, b, b, c, d]
        self.sand_vao = ctx.vertex_array(self.sand_prog, [(ctx.buffer(v.astype("f4").tobytes()), "3f", "p")],
                                         ctx.buffer(np.array(q, "u4").tobytes()))
        for t in (self.col_tex, self.dep_tex):
            t.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.add_tex = ctx.texture((self.w, self.h), 4, dtype="f2")
        self.add_fbo = ctx.framebuffer([self.add_tex])
        self.hdr_tex = ctx.texture((self.w, self.h), 4, dtype="f2")
        self.hdr_fbo = ctx.framebuffer([self.hdr_tex])
        for t in (self.add_tex, self.hdr_tex):
            t.repeat_x = t.repeat_y = False
        # Image moyennée à la taille de l'écran (suréchantillonnage)
        if self.ss > 1:
            self.res_tex = ctx.texture((self.nw, self.nh), 4, dtype="f2")
            self.res_tex.repeat_x = self.res_tex.repeat_y = False
            self.res_fbo = ctx.framebuffer([self.res_tex])
        else:
            self.res_tex = self.hdr_tex
        # Bloom : 5 niveaux, à partir de la moitié de la taille (de l'écran)
        self.down, self.up = [], []
        w, h = self.nw, self.nh
        for i in range(5):
            w, h = max(w // 2, 1), max(h // 2, 1)
            d = ctx.texture((w, h), 4, dtype="f2"); u = ctx.texture((w, h), 4, dtype="f2")
            for t in (d, u): t.repeat_x = t.repeat_y = False
            self.down.append((d, ctx.framebuffer([d]))); self.up.append((u, ctx.framebuffer([u])))

    def tex(self, f, srgb=True, repeat=True, cap=True):
        if f is None: return self.white
        key = (f, srgb, repeat)
        if key not in self.textures:
            size, px = load_pixels(f, cap)
            # couleurs en sRGB (la carte les remet en linéaire), données telles quelles
            t = self.ctx.texture(size, 4, px, internal_format=0x8C43 if srgb else None)
            t.build_mipmaps(); t.repeat_x = t.repeat_y = repeat
            t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            t.anisotropy = 8.0
            self.textures[key] = t
        return self.textures[key]

    def _vao(self, it):
        key = (it.mesh, it.sub)
        if key in self.meshes: return self.meshes[key]
        a = owscene.mesh_arrays(it.mesh)
        idx = a.get(f"idx{it.sub}")
        if idx is None or "nrm" not in a or len(idx) == 0:
            self.meshes[key] = None; return None
        n = len(a["pos"])
        def get(k, c, default):
            v = a.get(k)
            if v is None: return np.tile(np.array(default, "f4"), (n, 1))
            return v[:, :c].astype("f4")
        data = np.hstack([get("pos", 3, [0, 0, 0]), get("nrm", 3, [0, 1, 0]), get("uv0", 2, [0, 0]),
                          get("col", 4, [1, 1, 1, 1]), get("tan", 4, [1, 0, 0, 1])]).astype("f4")
        vbo = self.ctx.buffer(data.tobytes())
        ibo = self.ctx.buffer(idx.astype("u4").tobytes())
        vao = self.ctx.vertex_array(self.mesh_prog, [(vbo, "3f 3f 2f 4f 4f", "pos", "nrm", "uv0", "col", "tan")], ibo, skip_errors=True)
        self.meshes[key] = vao
        return vao

    def _svao(self, it):
        a = owscene.mesh_arrays(it.mesh)
        idx = a.get(f"idx{it.sub}")
        if idx is None or len(idx) == 0: return None
        n = len(a["pos"])
        def get(k, c, default):
            v = a.get(k)
            if v is None:
                if k == "nrm": return (a["pos"] / np.linalg.norm(a["pos"], axis=1, keepdims=True)).astype("f4")
                return np.tile(np.array(default, "f4"), (n, 1))
            return v[:, :c].astype("f4")
        data = np.hstack([get("pos", 3, 0), get("nrm", 3, 0), get("uv0", 2, [0, 0]), get("col", 4, [1, 1, 1, 1])]).astype("f4")
        return self.ctx.vertex_array(self.shell_prog, [(self.ctx.buffer(data.tobytes()), "3f 3f 2f 4f", "pos", "nrm", "uv0", "col")],
                                     self.ctx.buffer(idx.astype("u4").tobytes()), skip_errors=True)

    def render_shells(self, st, T, VP):
        """Coquilles transparentes du jeu : brouillards, puis atmosphères, puis effets additifs."""
        ctx = self.ctx
        self.fbo_shell.use()
        sp = self.shell_prog
        ctx.enable(moderngl.DEPTH_TEST | moderngl.BLEND)
        self.fbo_shell.depth_mask = False
        sunR = float(st.rs) if not st.sun.exploded else 0.0
        c = self.cam
        for k, v in (("camDir", tuple(c.cd)), ("camBack", c.cam_back), ("camEye", c.eye4()), ("T", T), ("fogOnSky", 0), ("sunR", sunR)):
            if k in sp: sp[k].value = v
        self.dep_tex.use(0)
        if "depT" in sp: sp["depT"].value = 0
        order = sorted(self.shells, key=lambda x: {2: 0, 0: 1, 1: 1, 3: 2, 4: 3}[x[2]["kind"]])
        for it, vao, b in order:
            bd = it.body
            if not self._onscreen[bd]: continue
            M = st.models[bd] @ it.M
            if bd == "ship" and "ThrusterFlame" in it.path:
                # longueur de chaque flamme = ressort du jeu (sim.ship), pivot à la tuyère
                f = float(st.ship_flames[SHIP_FLAME_IDX[it.path.split("/")[-2]]]) if st.visible("ship") else 0.0
                if f < 0.02: continue
                M = M @ np.diag([f, f, f, 1.0])
            if "flameGain" in sp:     # agrandi k fois : surface ×k², lumière gardée à ×k
                sp["flameGain"].value = (float(getattr(st, "ship_fade", 1.0)) / max(float(st.scale.get("ship", 1.0)), 1.0)
                                         * sim.smoothstep(4.0, 20.0, getattr(self, "_ship_px", 20.0))) if bd == "ship" else 1.0
            sp["MVP"].write(((self.VPsat if bd == "sat" else self._VPship if bd == "ship" else VP) @ M).T.astype("f4").tobytes()); sp["M"].write(M.T.astype("f4").tobytes())
            sp["center"].value = tuple(st.pos[bd]); sp["bodyScale"].value = float(st.scale.get(bd, 1.0))
            if "L_col" in sp: sp["L_col"].value = tuple(st.sun.light_on(float(np.linalg.norm(st.pos[bd]))))
            sp["kind"].value = b["kind"]
            for name, unit in (("tA", 1), ("tB", 2), ("tNoise", 3)):
                t = b["tex"].get(name)
                self.tex(t[0] if t else None, srgb=False).use(unit)
                if name in sp: sp[name].value = unit
                st_name = {"tA": "stA", "tB": "stB"}.get(name)
                if st_name and st_name in sp: sp[st_name].value = tuple(t[1]) if t else (1, 1, 0, 0)
            for k in ("C0", "Q0", "Q1"):
                if k in sp: sp[k].value = tuple(b[k])
            if "hasRamp" in sp: sp["hasRamp"].value = b["hasRamp"]
            if "noiseMag" in sp: sp["noiseMag"].value = b["Q1"][0] if b["kind"] == 4 else 0.0
            if "noiseSpeed" in sp: sp["noiseSpeed"].value = b["Q1"][1]
            if b["blend"] == "add":
                ctx.blend_func = (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE)
            else:
                ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE)
            # Fog (Far) : ZTest Greater dans le jeu (ne couvre que la géométrie DEVANT
            # sa face arrière) ; avec « < » il n'était jamais dessiné.
            ctx.depth_func = ">" if b["kind"] == 2 else "<"
            if b["cull"] == "front":
                ctx.enable(moderngl.CULL_FACE); ctx.cull_face = "front"
            else:
                ctx.disable(moderngl.CULL_FACE)
            vao.render()
        self.fbo_shell.depth_mask = True
        ctx.depth_func = "<"
        ctx.disable(moderngl.BLEND | moderngl.CULL_FACE)
        ctx.blend_func = moderngl.DEFAULT_BLENDING

    def _groups(self):
        """Morceaux de croûte de Cravité (82 ProxyBrittleHollowFragment du jeu, liste dans
        bh_fragments.json) : les roches de la Lanterne les cassent (lantern_meteors), puis ils
        tombent dans le trou noir et ressortent par le trou blanc (voir _frag_at_white_hole).
        Les pôles et le Carrefour sont fixes. Les triangles du sol servent aux impacts."""
        import json
        self.frag, self.frag_geo = {}, []
        try:
            info = json.load(open(os.path.join(owscene.ASSETS, "bh_fragments.json")))
        except (OSError, ValueError):
            info = []
        idx = {f["path"]: k for k, f in enumerate(info)}
        roots = sorted(idx, key=len, reverse=True)
        cen = [[] for _ in info]
        tris, tid = [], []
        for it, vao, mode in self.items:
            if it.body != "bh" or not it.path.startswith("/BrittleHollow_DistantProxy/Proxy_BH/") or "BlackHoleRenderer" in it.path:
                continue
            k = next((idx[r] for r in roots if it.path == r or it.path.startswith(r + "/")), -1)
            ar = owscene.mesh_arrays(it.mesh)
            if k >= 0:
                self.frag[it.path] = k
                a = ar["aabb"]
                cen[k].append((it.M @ np.array([*a[:3], 1]))[:3])
            ix = ar.get(f"idx{it.sub}")
            if ix is None:
                continue
            P = (it.M[:3, :3] @ ar["pos"][:, :3].T).T + it.M[:3, 3]
            tris.append(P[ix.reshape(-1, 3)].astype(np.float32)); tid.append(np.full(len(ix) // 3, k))
        r0 = []
        for k in range(len(info)):
            c = np.mean(cen[k], axis=0) if cen[k] else np.array([0.0, 300.0, 0.0])
            r = float(np.linalg.norm(c))
            L = 200.0 + 450.0 * sim.h11(k * 3.17 + 0.61)          # DebrisLeash : Random.Range(200, 650)
            self.frag_geo.append((c / r, r, L)); r0.append(r)
        if info and tris:
            lantern_meteors.METEORS.setup_bh(info, r0, np.concatenate(tris), np.concatenate(tid))

    @staticmethod
    def _frag_at_white_hole(st, it, ta, d, r, L):
        """Fragment de Cravité après le trou noir (WhiteHoleVolume, DebrisLeash) :
        il ressort du trou blanc à l'opposé de son point d'entrée (TransformPoint
        de -position d'entrée), même orientation relative ; il grossit de 0,1 à 1
        (x1,05 par pas de 0,02 s, ~0,94 s), est éjecté à 20 m/s, freine à 5 m/s²
        pour s'arrêter à L (200-650 m) puis reste immobile autour du trou blanc."""
        if ta < 0: return None
        g = math.log(10.0) / (50.0 * math.log(1.05))              # durée de croissance
        if ta < g:
            s, dist = 0.1 * 1.05 ** (ta * 50.0), 0.0
        else:
            t = ta - g
            cruise = max(L - 40.0, 0.0) / 20.0                    # 40 m = 20²/(2*5) de freinage
            if t < cruise: dist = 20.0 * t
            else:
                u = min(t - cruise, 4.0)
                dist = min(L - 40.0 + 20.0 * u - 2.5 * u * u, L)
            s = 1.0
        c = d * r
        Tc = np.eye(4); Tc[:3, 3] = -c
        Sm = np.diag([s, s, s, 1.0])
        Tp = np.eye(4); Tp[:3, 3] = -d * dist
        return st.models["wh"] @ Tp @ Sm @ Tc @ it.M

    # ---------- rendu ----------
    def view_proj(self):
        return self.cam.view_proj(self.total_w, self.h, self.panel_x, self.w)

    PICK_ALIAS = {"ring": "stranger", "barrel": "opc", "muzzle": "opc", "fbarrel": "opc", "fmuzzle": "opc"}

    def pick(self, st, cam, gx, gy, min_px=30.0):
        """Astre sous le point (gx, gy) du panorama (px de l'écran, origine en bas à gauche), ou None."""
        gx, gy, min_px = gx * self.ss, gy * self.ss, min_px * self.ss
        best = None
        half = self.total_w * 0.5
        bodies = list(self.core_rad) + ["sun"]
        for b in bodies:
            if b == "sun":
                if st.sun.exploded: continue
                p, R = np.zeros(3), float(st.rs)
            else:
                if not self._visible(st, b, cam): continue
                p, R = st.pos[b], self.core_rad[b] * float(st.scale.get(b, 1.0))
            if b == "sat" and cam.overview:      # dessiné dans sa propre perspective
                q = self.sat_view_full() @ np.array([*p, 1.0])
                if q[3] <= 0: continue
                sx, sy = q[0] / q[3] * half + half, q[1] / q[3] * self.h * 0.5 + self.h * 0.5
                rpx = R * q[3] ** -1 * self.sat_view_full()[1, 1] * self.h * 0.5
                depth = 0.0
            else:
                u, depth = cam.screen(p)
                if u is None: continue
                sx, sy = half + u[0] * half, self.h * 0.5 + u[1] * half
                rpx = R * cam.px_per_m(p) * half
            d = math.hypot(gx - sx, gy - sy) / max(rpx * 1.15, min_px)
            if d <= 1.0:
                key = (depth if rpx >= min_px and d <= 1.0 / 1.15 else 1e12 + d, d)
                if best is None or key < best[0]: best = (key, b)
        return self.PICK_ALIAS.get(best[1], best[1]) if best else None

    @staticmethod
    def _visible(st, b, cam):
        """Visible pour cette caméra : comme la vue d'ensemble, plus l'Œil de l'univers et
        la Lune quantique près de lui quand la caméra les a suivis (cam.eye_on, camera.py)."""
        if getattr(cam, "eye_on", False) and (b == "eye" or (b == "qm" and st.qm_at_eye)):
            return True
        return st.visible(b)

    def _ship_w(self, st):
        """Part de la perspective du satellite pour le vaisseau (0 en vue zoomée)."""
        return float(getattr(st, "ship_satw", 0.0)) * (1.0 - sim.smoothstep(0.0, 0.3, float(self.cam.zoom)))

    def sat_view_full(self):
        cam, pw, px = self.cam, self.w, self.panel_x
        try:
            self.cam = camera.overview(); self.w, self.panel_x = self.total_w, 0.0
            return self.sat_view()
        finally:
            self.cam, self.w, self.panel_x = cam, pw, px

    def sat_view(self):
        """Perspective du satellite (tout près de la caméra) : même caméra que la vue
        orthographique, champ sim.SAT_FOV sur tout le panorama, puis recadrage sur ce
        panneau. Profondeur forcée tout devant : SAT_DIST ± 10 m -> z_ndc -1 .. -0,99
        (assez de précision pour que cerclages et planches ne se battent pas)."""
        c = self.cam
        if self.sat_world():                      # satellite visé : un objet comme un autre
            return self.view_proj()
        cr, cu, cd = sim.camera()
        V = np.eye(4)
        V[0, :3], V[1, :3], V[2, :3] = cr, cu, cd
        V[2, 3] = CAM_BACK
        t = math.tan(math.radians(sim.SAT_FOV) / 2)
        asp = self.total_w / self.h
        P = np.zeros((4, 4))
        P[0, 0] = 1 / t; P[1, 1] = asp / t
        n, f = sim.SAT_DIST - 10.0, sim.SAT_DIST + 10.0
        b = 0.01 * n * f / (n - f)                   # z_ndc = a + b/z
        P[2, 2] = -1.0 - b / n; P[2, 3] = b
        P[3, 2] = 1.0
        A = np.eye(4)
        A[0, 0] = self.total_w / self.w
        A[0, 3] = (self.total_w - 2 * self.panel_x) / self.w - 1   # x' = a*x + b*w (w = z vue)
        # pendant un zoom il glisse hors de l'écran (en bas à droite), et revient au retour
        e = sim.smoothstep(0.0, 1.0, min(c.zoom * 1.6, 1.0))
        Sh = np.eye(4); Sh[0, 3] = 0.7 * e; Sh[1, 3] = -0.7 * e
        return A @ Sh @ P @ V

    def sat_world(self):
        """Le satellite est-il dessiné à sa vraie place (caméra du zoom qui le vise) ?"""
        c = self.cam
        return not c.overview and (c.target == "sat" or (c.zoom >= 0.999 and c.persp))

    @staticmethod
    def _sky_w(c):
        """0 -> 1 pendant l'ouverture du champ d'un zoom (FOV0 quasi nul -> HFOV), en échelle log :
        passage en douceur du ciel « fenêtre » de la vue d'ensemble à la vraie perspective."""
        if c.overview or c.tanh <= 0.0:
            return 0.0
        t0, t1 = math.tan(camera.FOV0 / 2), math.tan(camera.HFOV / 2)
        w = min(max(math.log(c.tanh / t0) / math.log(t1 / t0), 0.0), 1.0)
        return w * w * (3.0 - 2.0 * w)

    def render(self, T, target, cam=None, st=None):
        st = st or sim.State(T)
        self.cam = cam or camera.overview()
        c = self.cam
        ctx = self.ctx
        VP = self.view_proj()
        VPsat = self.VPsat = self.sat_view()
        # vaisseau près du satellite (devant la caméra) : glisse de la vue d'ensemble à la
        # perspective du satellite (mélange des deux projections, continu)
        w = self._ship_w(st)
        self._VPship = VP if w <= 0.0 else (1.0 - w) * VP + w * VPsat
        if "ship" in st.pos:          # agrandi en vue d'ensemble, vraie taille une fois zoomé
            # près d'une surface (pas de tir, orbite basse) : moins agrandi, pour ne pas la traverser
            k0 = min(SHIP_SCALE, max(1.0, float(getattr(st, "ship_grow", SHIP_SCALE))))
            k0 += (1.0 - k0) * self._ship_w(st)          # près du satellite : vraie taille, en perspective
            k = k0 + (1.0 - k0) * sim.smoothstep(0.0, 1.0, float(c.zoom))
            # taille minimale à l'écran (sinon, au loin, le vaisseau et ses flammes font moins
            # d'un pixel et clignotent selon qu'ils tombent ou non sur un pixel)
            px = SHIP_LEN * float(c.px_per_m(st.pos["ship"])) * 0.5 * self.total_w / SS
            if px * k < SHIP_MIN_PX:
                k = min(max(k, SHIP_MIN_PX / max(px, 1e-9)), SHIP_SCALE)
            self._ship_px = px * k               # taille finale à l'écran (pixels)
            st.scale = dict(st.scale, ship=k)
            # agrandi autour des pieds : posé, il reste sur le sol
            Rsh = st.rot["ship"]
            st.models["ship"] = sim.model(st.pos["ship"] + (k - 1.0) * sim.SHIP_FEET * Rsh[:, 1], Rsh, k)
        # --- Passe 3D ---
        self.fbo.use()
        self.fbo.clear(0, 0, 0, 0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        ctx.disable(moderngl.CULL_FACE)
        ctx.front_face = "cw"          # Unity décrit ses triangles dans l'autre sens
        mp = self.mesh_prog
        sn = st.sun
        mp["T"].value = T
        mp["camDir"].value = tuple(c.cd)
        mp["camBack"].value = c.cam_back
        if "camEye" in mp: mp["camEye"].value = c.eye4()
        if "ambient" in mp: mp["ambient"].value = (AMBIENT,) * 3       # jeu : 0 ; un soupçon pour deviner les faces de nuit
        self._last_mat = None
        u_mvp, u_m, u_c, u_l = mp["MVP"], mp["M"], mp["center"], mp["L_col"]
        # uniforms facultatifs, cherchés une fois (« "x" in mp » parcourt tout le programme)
        u_vis, u_mt, u_rim, u_ld, u_bs, u_cut = (mp.get(k, None) for k in ("vis", "matTweak", "rim", "lightDir", "bodyScale", "cut"))
        at_cache = self.__dict__.setdefault("_at_cache", {})
        light = {b: sn.light_on(float(np.linalg.norm(st.pos[b]))).astype("f4").tobytes() for b in st.pos}
        self._onscreen = {}
        for b in self.body_rad:
            q = VP @ np.array([*st.pos[b], 1.0])
            R = 1.5 * self.body_rad[b] * float(st.scale.get(b, 1.0))
            if c.persp:                  # perspective : derrière la caméra ou hors du champ ?
                if q[3] < -R: self._onscreen[b] = False; continue
                w = max(q[3], 1e-3)
                ok = q[3] < R or (abs(q[0]) < w + R * abs(VP[0, :3]).max() and abs(q[1]) < w + R * abs(VP[1, :3]).max())
            else:
                ok = abs(q[0]) < 1.0 + R * abs(VP[0, :3]).max()
            self._onscreen[b] = self._visible(st, b, c) and ok
        if "sat" in self._onscreen and not self.sat_world():   # vu en perspective tout près de la caméra : test dans sa propre vue
            q = VPsat @ np.array([*st.pos["sat"], 1.0])
            self._onscreen["sat"] = abs(q[0] / q[3]) < 1.3
        if "ship" in self._onscreen and self._ship_w(st) > 0.0:   # vaisseau en partie en perspective
            q = self._VPship @ np.array([*st.pos["ship"], 1.0])
            self._onscreen["ship"] = self._visible(st, "ship", c) and abs(q[0] / max(q[3], 1e-6)) < 1.3
        for it, vao, mode in self.items:
            b = it.body
            if not self._onscreen[b] and not (b == "bh" and it.path in self.frag): continue
            if it.anim:                  # voiles : ne bougent que pendant l'ouverture (12 s)
                hit = at_cache.get(id(it))
                if hit is None or hit[0] != st.sail_t:
                    hit = at_cache[id(it)] = (st.sail_t, it.at(self.sail_clip, st.sail_t))
                M = st.models[b] @ hit[1]
            else:
                M = st.models[b] @ it.M
            if b == "lantern" and "LavaSphere" in it.path:
                M = st.models[b] @ it.M @ np.diag([st.lava_scale / 0.975] * 3 + [1])   # MoltenCore_VM : 0,975 dans la scène
            at_wh = False
            if b == "bh" and it.path in self.frag:
                k = self.frag[it.path]
                d, r, L = self.frag_geo[k]
                fs = lantern_meteors.METEORS.frag_state(k, T)     # cassé par les roches de la Lanterne
                if fs is not None and fs[0] == "wh":
                    if not self._onscreen.get("wh"): continue
                    M = self._frag_at_white_hole(st, it, fs[1], d, r, L)
                    if M is None: continue
                    at_wh = True
                elif fs is not None:
                    Tm = np.eye(4); Tm[:3, 3] = -d * fs[1]
                    M = st.models[b] @ Tm @ it.M
            u_mvp.write(((VPsat if b == "sat" else self._VPship if b == "ship" else VP) @ M).T.astype("f4").tobytes())
            u_m.write(M.T.astype("f4").tobytes())
            ew = b in ("stranger", "ring")
            if u_vis is not None: u_vis.value = float(st.stranger_vis) if ew else sim.fake_vis(b[1:], st.T) if b in ("fbarrel", "fmuzzle") else 1.0
            oc = b in sim.OPC_BODIES
            if u_mt is not None: u_mt.value = tuple(sim.STRANGER_MAT) if ew else tuple(sim.OPC_MAT) if oc else tuple(SHIP_MAT) if b == "ship" else (1.0, 1.0)
            if u_rim is not None: u_rim.value = sim.OPC_RIM if oc else 0.0
            if u_ld is not None: u_ld.value = tuple(sim.SAT_LIGHT) if b == "sat" else (0.0, 0.0, 0.0)
            bl = "wh" if at_wh else b
            u_c.write(st.pos[bl].astype("f4").tobytes())
            u_l.write(light[bl] if bl != "sat" else (np.frombuffer(light[bl], "f4") * sim.SAT_LIGHT_GAIN).astype("f4").tobytes())
            if u_bs is not None: u_bs.value = float(st.scale.get(b, 1.0))
            if u_cut is not None: u_cut.value = 1.0 - float(getattr(st, "ship_fade", 1.0)) if b == "ship" else 0.0
            self.bind_material(it.mat, mode)
            vao.render()
        # --- Roches de la Lanterne (incandescentes) et leur fumée opaque ---
        if self._onscreen.get("bh") or self._onscreen.get("lantern"):
            if self.rock_vao is not None:
                for p, R, fade, _ in lantern_meteors.METEORS.rocks(T, st):
                    M = np.eye(4); M[:3, :3] = R; M[:3, 3] = p
                    u_mvp.write((VP @ M).T.astype("f4").tobytes())
                    u_m.write(M.T.astype("f4").tobytes())
                    if u_vis is not None: u_vis.value = float(fade)
                    if u_mt is not None: u_mt.value = (1.0, 1.0)
                    if u_rim is not None: u_rim.value = 0.0
                    if u_ld is not None: u_ld.value = (0.0, 0.0, 0.0)
                    if u_bs is not None: u_bs.value = 1.0
                    if u_cut is not None: u_cut.value = 0.0
                    u_c.write(st.pos["bh"].astype("f4").tobytes())
                    u_l.write(light["bh"])
                    self.bind_material(self.rock_item.mat, "standard")
                    self.rock_vao.render()
            self.smoke_fx.render(lantern_meteors.METEORS.smoke(T, st), VP, self.fbo, (c.cr, c.cu, c.cd),
                                 c.cam_back, c.eye4(), np.frombuffer(light["bh"], "f4"))
        self.fbo_depth.use()
        for b, rr in (("ash", st.r_ash_sand), ("ember", st.r_emb_sand)):
            if rr > 1.0 and self._onscreen.get(b, True):
                Ms = np.eye(4); Ms[:3, :3] *= rr * 0.995; Ms[:3, 3] = st.pos[b]
                self.sand_prog["MVP"].write((VP @ Ms).T.astype("f4").tobytes())
                self.sand_vao.render()
        self.fbo.use()
        self.render_shells(st, T, VP)
        self.fbo.use(); ctx.enable(moderngl.DEPTH_TEST)
        # --- Nuage de la supernova (opaque, dans la même passe que les planètes) ---
        neb = sn.nebula()
        if neb:
            cr, cu, cd = c.cr, c.cu, c.cd
            inst = np.array([[*p, size, ang, fr, a, u] for p, size, ang, fr, a, u in neb], "f4")
            self.neb_ibuf.write(inst.tobytes())
            npg = self.neb_prog
            npg["VP"].write(VP.T.astype("f4").tobytes())
            npg["camR"].value, npg["camU"].value, npg["camDir"].value = tuple(cr), tuple(cu), tuple(cd)
            npg["camBack"].value = c.cam_back
            npg["emission"].value = tuple(NEB_EMIS); npg["albedo"].value = tuple(NEB_ALB)
            npg["light"].value = tuple(sn.blast * sn.flash)
            self.neb_atlas.use(0); npg["atlas"].value = 0
            self.neb_vao.render(moderngl.TRIANGLE_STRIP, instances=len(inst))

        # --- Éruptions solaires (additives) ---
        ctx.disable(moderngl.DEPTH_TEST)
        self.add_fbo.use(); self.add_fbo.clear(0, 0, 0, 0)
        fl = sn.flares()
        if fl:
            ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.ONE, moderngl.ONE
            fp = self.flare_prog
            self.col_tex.use(0); self.dep_tex.use(1); self.flare_noise.use(3)
            fp["meshCol"].value, fp["meshT"].value, fp["maskTex"].value, fp["noiseTex"].value = 0, 1, 2, 3
            fp["R"].value, fp["camBack"].value = sn.R, c.cam_back
            fp["camDir"].value = tuple(c.cd)
            if "camEye" in fp: fp["camEye"].value = c.eye4()
            for kind, M, age in fl:
                colr, alpha, cut, scroll = sn.flare_params(kind, age)
                if alpha <= 0: continue
                mask = self.flare_masks[kind]
                if mask is not None: mask.use(2)
                fp["hasMask"].value = 1 if mask is not None else 0
                fp["MVP"].write((VP @ M).T.astype("f4").tobytes()); fp["M"].write(M.T.astype("f4").tobytes())
                fp["color"].value = tuple(colr); fp["alpha"].value = alpha; fp["cutoff"].value = cut
                fp["age"].value = age; fp["uvScroll"].value = tuple(scroll)
                self.flare_vao[kind].render()
            ctx.disable(moderngl.BLEND)

        # --- Balise du satellite : halo qui pulse (additif) ---
        a = sim.sat_beacon(T)
        if a > 0 and self._onscreen.get("sat") and st.visible("sat") and not self.sat_world():
            q = VPsat @ st.models["sat"] @ np.array([*sim.SAT_BEACON_POS, 1.0])
            if q[3] > 0:
                ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.ONE, moderngl.ONE
                self.add_fbo.use(); self.beacon_tex.use(0)
                bp = self.beacon_prog
                bp["tex"].value = 0
                bp["rect"].value = (q[0] / q[3], q[1] / q[3], sim.SAT_BEACON_SIZE * self.h / self.w, sim.SAT_BEACON_SIZE)
                bp["color"].value = sim.SAT_BEACON_COLOR; bp["alpha"].value = a
                self.beacon_vao.render(moderngl.TRIANGLE_STRIP)
                ctx.disable(moderngl.BLEND)

        # --- Éclairs de Léviathe (additifs, même cible que les éruptions) ---
        self.gd_lightning.render(T, st, VP, self.add_fbo, self.col_tex, self.dep_tex, c.cd, c.cam_back, c.eye4())
        # --- Œil de l'univers : symbole (assombrit col_tex) et éclairs (additifs) ---
        if self._onscreen.get("eye"):
            self.eye_fx.render(T, st, VP, self.add_fbo, self.col_tex, self.dep_tex, c.cd, c.cam_back, c.eye4())
        # --- Tir du lance-sondes : éclair, étincelles, éclairs bleus, traînée et balise de la sonde ---
        self.opc_fx.render(T, st, VP, self.add_fbo, self.col_tex, self.dep_tex, (c.cr, c.cu, c.cd), c.cam_back)
        # --- Roches de la Lanterne : vol, traînée, éclair d'impact (additifs) ---
        if self._onscreen.get("bh") or self._onscreen.get("lantern"):
            ps = lantern_meteors.METEORS.particles(T, st, px=lambda p: float(c.px_per_m(p)) * 0.5 * self.total_w / self.ss)
            if ps:
                self.meteor_fx.render(T, st, VP, self.add_fbo, self.col_tex, self.dep_tex, (c.cr, c.cu, c.cd), c.cam_back, ps)

        # --- Composition (image linéaire HDR) ---
        self.hdr_fbo.use()
        cp = self.comp_prog
        self.col_tex.use(0); self.dep_tex.use(1)
        mat = sn.mat
        u = {
            "meshCol": 0, "meshT": 1, "T": T, "Tm": st.Tm, "RS": st.rs, "LI": st.li, "LC": tuple(st.lc),
            "WALL": st.wall, "TSN": st.tsn, "GROW": st.grow, "RED": st.red, "WHITE": st.white,
            "res": (self.w, self.h), "panelX": float(self.panel_x), "totalW": float(self.total_w),
            "halfW": sim.HALFW, "elev": sim.ELEV, "camBack": c.cam_back,
            "camR": tuple(c.cr), "camU": tuple(c.cu), "camD": tuple(c.cd), "camO": tuple(c.O),
            "camS": c.S, "camTan": c.tanh, "pxSun": c.px_per_m(np.zeros(3)), "skyFree": 0 if c.overview else 1,
            "skyW": self._sky_w(c),
            "rAsh": st.r_ash_sand, "rEmb": st.r_emb_sand, "sandOn": st.sand_on,
            "comVel": tuple(st.comet_vel), "comR": st.comet_r, "comAlive": 1.0 if st.comet_alive else 0.0,
            "stAlive": 1.0 if st.st_alive else 0.0, "lava": st.lava,
            "sunCol": tuple(mat["_Color"][:3]), "colorTime": float(mat["_ColorTime"]), "rampSel": sn.ramp,
            "scMain": tuple(mat["_WaveScaleMain"]), "mvMain": tuple(mat["_WaveMovementMain"]),
            "scMacro": tuple(mat["_WaveScaleMacro"]), "mvMacro": tuple(mat["_WaveMovementMacro"]),
            "scSpot": tuple(mat["_WaveScaleSunspot"]), "mvSpot": tuple(mat["_WaveMovementSunspot"]),
            "skyCol": tuple(sn.sky), "snR": sn.wall, "snA": sn.wall_a, "shR": sn.shock, "shA": sn.shock_a,
            "snTs": sn.ts, "qmVis": 1.0 if st.qm_visible else 0.0,
        }
        for k in ("sunstation", "ash", "ember", "th", "attlerock", "bh", "lantern", "gd", "opc", "db", "comet", "qm", "wh", "whs"):
            u["p_" + k] = tuple(st.pos[k])
        for k, v in u.items():
            if k in self._comp_names: cp[k].value = v
        self._stars_gpu.bind(cp, self.sky_tex, self.sky, 2)
        for unit, (name, t) in enumerate(self.sun_tex.items(), start=16):
            t.use(unit)
            if name in self._comp_names: cp[name].value = unit
        self.add_tex.use(14)
        if "addTex" in self._comp_names: cp["addTex"].value = 14
        self.quad.render()

        # --- Moyenne des SS x SS pixels internes -> taille de l'écran ---
        if self.ss > 1:
            self.res_fbo.use(); self.hdr_tex.use(0)
            self.resolve_prog["src"].value = 0
            self.resolve_quad.render()
        # --- Bloom (comme la caméra du jeu : seuil 1,1, intensité 0,5) ---
        dp = self.down_prog
        src = self.res_tex
        for i, (d, fb) in enumerate(self.down):
            fb.use(); src.use(0); dp["src"].value = 0
            dp["texel"].value = (1.0 / src.width, 1.0 / src.height)
            dp["prefilter"].value = 1 if i == 0 else 0
            dp["threshold"].value, dp["knee"].value = BLOOM_THRESHOLD, BLOOM_KNEE
            self.down_quad.render()
            src = d
        upg = self.up_prog
        cur = self.down[-1][0]
        for i in range(len(self.down) - 2, -1, -1):
            u_t, fb = self.up[i]
            fb.use(); cur.use(0); self.down[i][0].use(1)
            upg["src"].value, upg["base"].value = 0, 1
            upg["texel"].value = (1.0 / cur.width, 1.0 / cur.height)
            self.up_quad.render()
            cur = u_t
        # --- Image finale ---
        target.use()
        fp = self.final_prog
        self.res_tex.use(0); cur.use(1)
        fp["hdr"].value, fp["bloom"].value = 0, 1
        fp["margin"].value = (float(self.margin), 0.0)
        fp["full"].value = (float(self.nw), float(self.nh))
        fp["intensity"].value = BLOOM_INTENSITY
        fp["fade"].value = self.appear * sim.smoothstep(0.0, 3.5, T) * (1.0 - sim.smoothstep(1358.0, 1366.0, T))
        fp["T"].value = T
        self.eye_mask.use(2); fp["eyeMask"].value = 2
        fp["eyeSet"].value = (float(st.blink), EYE_BLEND, float(self.panel_x / self.ss + self.margin))
        fp["eyeFull"].value = (float(self.total_w / self.ss), float(self.nh))
        self.final_quad.render()

    def bind_material(self, m, mode):
        """Applique un matériau déjà préparé (textures + uniformes en octets)."""
        key = self._mat_key(m, mode)
        if key == self._last_mat: return
        self._last_mat = key
        texs, ups = self._mats[key]
        for t, unit in texs: t.use(unit)
        for u, b in ups: u.write(b)

    @staticmethod
    def _mat_key(m, mode):
        return (id(m), mode)

    def _prepare_material(self, m, mode):
        """Traduit un matériau Unity en liste d'opérations, une fois pour toutes (ports_bind.py)."""
        key = self._mat_key(m, mode)
        if key in self._mats: return
        real = self.mesh_prog
        b = pb.bind_opaque(m or {"shader": "Standard"}) or pb.bind_opaque({"shader": "Standard"})
        texs = []
        stv = [(1, 1, 0, 0)] * len(SAMPLERS)
        for unit, name in enumerate(SAMPLERS):
            t = b["tex"].get(name)
            if t:
                texs.append((self.tex(t[0], srgb=False), unit)); stv[unit] = t[1]   # le shader décode le sRGB lui-même
            else:
                texs.append((self.flat if name in ("tBump", "tB1", "tB2", "tB3", "tX2") else self.white, unit))
        ups = []
        def U(name, val, dt="f4"):
            if name in real: ups.append((real[name], np.array(val, dt).tobytes()))
        U("mode", b["mode"], "i4"); U("flags", b["flags"], "i4")
        U("ST", stv); U("C", b["C"]); U("P", b["P"])
        self._mats[key] = (texs, ups)


def offscreen(T, w=2560, h=720, out="frame.png"):
    ctx = moderngl.create_standalone_context(backend="egl")
    r = Renderer(ctx, w, h)
    img_tex = ctx.texture((w, h), 4)
    fbo = ctx.framebuffer([img_tex])
    r.render(T, fbo)
    Image.frombytes("RGBA", (w, h), fbo.read(components=4)).transpose(Image.FLIP_TOP_BOTTOM).convert("RGB").save(out)
    return r


if __name__ == "__main__":
    import sys
    T = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
    w = int(sys.argv[3]) if len(sys.argv) > 3 else 2560
    h = int(sys.argv[4]) if len(sys.argv) > 4 else 720
    offscreen(T, w, h, sys.argv[2] if len(sys.argv) > 2 else "frame.png")
