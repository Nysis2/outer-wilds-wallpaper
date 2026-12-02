"""Tir du lance-sondes orbital : effets du jeu en particules additives.

Valeurs lues dans la scène du jeu (outer-wilds-assets/specs/tools/opc_dump.py et
opc_mats.py, résumées par pssum.py) :
- Effects_NOM_ProbeLaunchExplosion (repère du canon, axe +Z = axe du tube) :
  * ProbeLaunch_Flash : à 43 m, 0,1 s après le tir, 1 particule de 0,3 s, 180 m de
    large, étirée le long du tube (force 6 m/s², échelle de vitesse -500), du blanc
    au violet (0,211 ; 0 ; 0,471), matériau ProbeLaunchTrail (_Color 120 ; 145 ; 1190) ;
  * ProbeLaunch_GeodeSparks : deux bouffées à 150 m et 300 m (les cassures du
    canon), 0,55 s après le tir, 25 à 35 morceaux dans une sphère de 23,8 m, 71 à
    97 m (x0,5 -> x2), 2 à 3 s, jaune (0,996 ; 0,796 ; 0,18) -> magenta -> noir,
    matériau GeodeDust (_Color 11,2) ;
  * ProbeLaunch_EnergyDischarge : 0,7 s après le tir, pendant 2,1 s (60/s au plus),
    boîte 60 x 60 x 222 m centrée à 150 m, vitesse 0 à 100 m/s le long du tube,
    40 à 60 m (x1 -> x4), 2 à 3 s, éclairs bleus (_Color 8,7 ; 7,7 ; 72,3).
- Sonde (NomaiProbe_Body) :
  * ProbeLaunch_Trail : 1 particule de 0,3 s à vitesse de simulation 0,06 (5 s
    réelles), 45 m de large, qui s'allonge (6 m/s² x 0,06 x 500 = 180 m/s) ;
  * NomaiProbe_BeaconLight : 1 particule de 180 s, 200 m, noir -> blanc (5 %) ->
    blanc (33 %) -> noir, Effects_SPA_Star_d x (1,59 ; 1,92 ; 15,7).
Écarts : les étincelles sont des vignettes (le jeu dessine un maillage de rocher) ;
couleurs HDR du jeu plafonnées (CAP), comme le reste du ciel.
"""
import math, numpy as np, moderngl
import sim

TEX = "extra/opc/"
CAP = 6.0                       # plafond par particule (bloom du fond : seuil 1,1)
GAIN = {"flash": 0.012, "trail": 0.012, "beacon": 0.6, "sparks": 0.2, "discharge": 0.04}
TRAIL_COL = np.array([120.341, 145.024, 1189.784])
BEACON_COL = np.array([1.592, 1.918, 15.738])
GEODE_COL = 11.212
ELEC_COL = np.array([8.722, 7.654, 72.313])

STAR, TRAIL, ELEC, SAND, STREAK, RING = 0, 1, 2, 3, 4, 5
# Écarts voulus par nico (02/11/2026) pour lire le tir à l'échelle du fond (canon ~10 px) :
# - traînée : une seule comète droite (corde du trajet des STREAK_S dernières secondes),
#   effilée et dégradée de la tête à la queue (remplace la traînée de 5 s du jeu) ;
# - éclair de bouche, onde de choc en anneau, tête de sonde lumineuse au départ (la
#   balise du jeu ne s'allume qu'en ~9 s).
STREAK_S, STREAK_W = 2.5, 34.0
STREAK_COL = np.array([0.55, 0.75, 3.2])
MUZZLE = np.array([0.0, 0.0, 330.0])          # sortie du tube (repère du canon)
FLASH_COL = np.array([2.2, 2.6, 6.0])
RING_COL = np.array([0.3, 0.45, 1.3])
HEAD_COL = np.array([1.2, 1.5, 5.0])


def lin(c):
    return np.asarray(c, float) ** 2.2


def grad(keys, u):
    """Dégradé Unity (interpolation linéaire entre clés (temps, valeur))."""
    if u <= keys[0][0]: return keys[0][1]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if u <= t1:
            f = (u - t0) / (t1 - t0) if t1 > t0 else 1.0
            return a + (b - a) * f
    return keys[-1][1]


WHITE_PURPLE = [(0.0, lin([1, 1, 1])), (0.997, lin([0.211, 0.0, 0.471])), (1.0, lin([0.211, 0.0, 0.471]))]
GEODE_C = [(0.0, lin([0.996, 0.796, 0.18])), (0.415, lin([0.647, 0.153, 0.322])), (1.0, np.zeros(3))]
GEODE_A = [(0.0, 0.0), (0.165, 1.0), (1.0, 0.0)]
ELEC_A = [(0.0, 0.0), (0.291, 1.0), (0.638, 1.0), (1.0, 0.0)]
BEACON_C = [(0.0, 0.0), (0.05, 1.0), (0.333, 1.0), (1.0, 0.0)]


def _emitters():
    """Tirage fixe des particules (repère du canon) : (naissance, vie, pos, vitesse, taille, angle, vignette)."""
    rng = np.random.default_rng(1001)
    L = sim.OPC_LAUNCH
    sparks = []
    for zc in (150.0, 300.0):
        for _ in range(int(rng.integers(25, 36))):
            d = rng.normal(size=3); d /= np.linalg.norm(d)
            p = np.array([0, 0, zc]) + d * 23.76 * rng.uniform() ** (1 / 3)
            # vitesse 2–3 m/s, freinée à 1 m/s (Limit Velocity, dampen 0,1)
            sparks.append((L + 0.55, rng.uniform(2, 3), p, d * 1.0, rng.uniform(71, 97),
                           rng.uniform(0, math.tau), float(rng.integers(0, 16))))
    # éclairs : débit 60 x courbe (0 -> 1 à 50 % -> 0) sur 2,1 s, tirages par la fonction de répartition
    keys = [(0.0, 0.0, 3.15, 3.15), (0.505, 1.0, 0.11, 0.11), (1.0, 0.0, -3.07, -3.07)]
    ts = np.linspace(0, 1, 401)
    rate = np.array([max(sim.curve(keys, t), 0.0) for t in ts])
    cdf = np.concatenate([[0], np.cumsum((rate[1:] + rate[:-1]) / 2 * np.diff(ts))])
    n = int(round(60 * 2.1 * cdf[-1]))
    elec = []
    for i in range(n):
        u = np.interp((i + rng.uniform()) / n * cdf[-1], cdf, ts)
        p = np.array([rng.uniform(-30, 30), rng.uniform(-30, 30), 150.0 + rng.uniform(-111.18, 111.18)])
        r = rng.normal(size=3); r /= np.linalg.norm(r)
        sph = p - np.array([0, 0, 150.0]); sph /= np.linalg.norm(sph)
        d = np.array([0, 0, 1.0]) * 0.65 + 0.25 * sph + 0.1 * r          # spherize 0,25, random 0,1
        d /= np.linalg.norm(d)
        elec.append((L + 0.7 + u * 2.1, rng.uniform(2, 3), p, d * rng.uniform(0, 100), rng.uniform(40, 60),
                     rng.uniform(0, math.tau), 0.0))
    return sparks, elec


SPARKS, ELEC_P = _emitters()
END = sim.OPC_LAUNCH + 6.0          # fin des effets du canon (la balise de la sonde dure 180 s)


def particles(T, st):
    """Instances à dessiner à l'instant T : (pos, largeur, rgb, angle, dir, longueur, texture, vignette)."""
    L = sim.OPC_LAUNCH
    out = []
    if T < L: return out
    R = sim.OPC_SHOT["R"]
    o = st.pos["opc"]
    W = lambda p: o + R @ p
    fwd = R[:, 2]
    if T < END:
        a = T - L
        if 0 <= a < 0.7:                                   # éclair de bouche
            u = a / 0.7
            out.append((W(MUZZLE), 260 + 420 * u, FLASH_COL * (1 - u) ** 3, 0.0, np.zeros(3), 0.0, STAR, -1.0))
        if 0 <= a < 0.9:                                   # onde de choc (rayon max ~250 m : Léviathe est à ~150 m)
            u = a / 0.9
            out.append((W(MUZZLE), 120 + 480 * (1 - (1 - u) ** 3), RING_COL * (1 - u) ** 2, 0.0, np.zeros(3), 0.0, RING, -1.0))
        a = T - L - 0.1
        if 0 <= a < 0.3:                                   # éclair dans le tube
            u = a / 0.3
            out.append((W(np.array([0, 0, 42.96])), 180 * (1 - u * u), grad(WHITE_PURPLE, u) * TRAIL_COL * GAIN["flash"],
                        0.0, fwd, max(3000.0 * a, 1.0), TRAIL, -1.0))
        for b, life, p, v, s, ang, tile in SPARKS:
            a = T - b
            if 0 <= a < life:
                u = a / life
                out.append((W(p + v * a), s * 2 * (0.25 + 0.75 * u), grad(GEODE_C, u) * grad(GEODE_A, u) * GEODE_COL * GAIN["sparks"],
                            ang, np.zeros(3), 0.0, SAND, tile))
        for b, life, p, v, s, ang, tile in ELEC_P:
            a = T - b
            if 0 <= a < life:
                u = a / life
                k = sim.curve([(0.0, 0.25, 0.0, 0.0), (1.0, 1.0, 1.9, 1.9)], u)
                out.append((W(p + v * a), s * 4 * k, grad(ELEC_A, u) * ELEC_COL * GAIN["discharge"],
                            ang, np.zeros(3), 0.0, ELEC, tile))
    pp, pv = st.probe_pos, st.probe_vel
    if pp is not None:
        a = T - L
        fade_all = min(1.0, (sim.PROBE_LIFE - a) / 20.0)      # s'éteint avec la balise
        tail = sim._interp(sim.OPC_SHOT["probe"], T - min(a, STREAK_S))
        d = tail - pp; ln = np.linalg.norm(d)
        if ln > 1.0:                                       # comète : corde droite tête -> queue
            out.append((pp, STREAK_W, STREAK_COL * fade_all, 0.0, d / ln, ln, STREAK, -1.0))
        h = max(0.0, 1 - a / 8.0) ** 2                     # tête lumineuse au départ
        if h > 0:
            out.append((pp, 160 + 140 * h, HEAD_COL * h, 0.0, np.zeros(3), 0.0, STAR, -1.0))
        c = grad(BEACON_C, a / sim.PROBE_LIFE)               # balise (dégradé en gamma -> linéaire)
        if c > 0:
            out.append((pp, 200.0, (c ** 2.2) * BEACON_COL * GAIN["beacon"], 0.0, np.zeros(3), 0.0, STAR, -1.0))
    return out


VERT = """#version 330
uniform mat4 VP; uniform vec3 camR, camU, camDir; uniform float camBack;
in vec2 corner;
in vec4 i0;   // position, largeur
in vec4 i1;   // couleur, angle
in vec4 i2;   // direction d'étirement, longueur (0 = vignette face caméra)
in vec2 i3;   // texture, vignette de l'atlas 4x4 (-1 = texture entière)
out vec2 uv; out vec3 col; out float tdepth; flat out int texi; flat out float tile;
void main() {
  vec3 w;
  if (i2.w > 0.0) {
    vec3 d = i2.xyz - camDir * dot(i2.xyz, camDir);
    float l = length(d);
    d = l > 1e-4 ? d / l : camR;
    vec3 b = cross(camDir, d);
    float along = corner.x * 0.5 + 0.5;                  // 0 = tête, 1 = queue
    w = i0.xyz + d * along * i2.w * l + b * corner.y * 0.5 * i0.w;
    uv = vec2(along, corner.y * 0.5 + 0.5);
  } else {
    float c = cos(i1.w), s = sin(i1.w);
    vec2 q = vec2(c * corner.x - s * corner.y, s * corner.x + c * corner.y) * 0.5 * i0.w;
    w = i0.xyz + camR * q.x + camU * q.y;
    uv = corner * 0.5 + 0.5;
  }
  col = i1.rgb; texi = int(i3.x); tile = i3.y;
  tdepth = dot(w, camDir) + camBack;
  gl_Position = VP * vec4(w, 1.0);
}
"""

FRAG = """#version 330
uniform sampler2D tStar, tTrail, tElec, tSand, meshCol, meshT;
uniform float cap;
in vec2 uv; in vec3 col; in float tdepth; flat in int texi; flat in float tile;
out vec4 o;
void main() {
  ivec2 px = ivec2(gl_FragCoord.xy);
  if (texelFetch(meshCol, px, 0).a > 0.5 && tdepth > texelFetch(meshT, px, 0).r) discard;   // derrière un astre
  vec2 t = uv;
  if (tile >= 0.0) t = vec2((mod(tile, 4.0) + uv.x) * 0.25, 1.0 - (floor(tile / 4.0) + 1.0 - uv.y) * 0.25);
  vec3 m;
  if (texi == 0) m = texture(tStar, t).rgb;
  else if (texi == 1) m = vec3(texture(tTrail, t).a * smoothstep(0.0, 0.12, uv.x));   // pas de bord net en tête
  else if (texi == 2) m = vec3(texture(tElec, t).a);
  else if (texi == 3) m = vec3(texture(tSand, t).a);
  else if (texi == 4) {                                   // comète : effilée, s'efface vers la queue
    float x = uv.x, w = mix(1.0, 0.12, x);
    float y = (uv.y - 0.5) * 2.0 / w;
    float head = smoothstep(0.0, 0.04, x);                // pas de bord net côté tête
    m = vec3(exp(-y * y * 5.0) * pow(1.0 - x, 2.2) * head);
    m += vec3(0.6, 0.8, 1.0) * exp(-y * y * 40.0) * pow(1.0 - x, 6.0) * head;   // cœur blanc
  } else {                                                // anneau de l'onde de choc
    float r = length(uv - 0.5) * 2.0;
    m = vec3(exp(-pow((r - 0.85) / 0.045, 2.0)) + 0.08 * smoothstep(0.85, 0.0, r) * (1.0 - smoothstep(0.85, 1.0, r)));
  }
  o = vec4(min(col * m, vec3(cap)), 0.0);
}
"""


class LaunchPass:
    def __init__(self, ctx, tex):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
        self.ibuf = ctx.buffer(reserve=512 * 56, dynamic=True)
        corners = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
        self.vao = ctx.vertex_array(self.prog, [(corners, "2f", "corner"), (self.ibuf, "4f 4f 4f 2f/i", "i0", "i1", "i2", "i3")])
        self.tex = [tex(TEX + "Effects_SPA_Star_d.png", repeat=False),
                    tex(TEX + "Effects_NOM_ProbeLaunchTrail_d.png", srgb=False, repeat=False),
                    tex(TEX + "LOD_Effects_GD_ElectricBarrier_d.png", srgb=False, repeat=False),
                    tex(TEX + "LOD_Effects_GD_SandParticles_d.png", srgb=False, repeat=False)]

    def render(self, T, st, VP, target_fbo, col_tex, dep_tex, cam, cam_back, ps=None):
        ps = particles(T, st) if ps is None else ps
        if not ps: return
        inst = np.array([[*p, w, *c, ang, *d, ln, tx, tl] for p, w, c, ang, d, ln, tx, tl in ps[:512]], "f4")
        self.ibuf.write(inst.tobytes())
        p = self.prog
        cr, cu, cd = cam
        p["VP"].write(VP.T.astype("f4").tobytes())
        p["camR"].value, p["camU"].value, p["camDir"].value = tuple(cr), tuple(cu), tuple(cd)
        p["camBack"].value = float(cam_back)
        p["cap"].value = CAP
        for unit, (name, t) in enumerate(zip(("tStar", "tTrail", "tElec", "tSand"), self.tex)):
            t.use(unit); p[name].value = unit
        col_tex.use(4); dep_tex.use(5)
        p["meshCol"].value, p["meshT"].value = 4, 5
        target_fbo.use()
        ctx = self.ctx
        ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.ONE, moderngl.ONE
        ctx.disable(moderngl.DEPTH_TEST)
        self.vao.render(moderngl.TRIANGLE_STRIP, instances=len(inst))
        ctx.disable(moderngl.BLEND)
