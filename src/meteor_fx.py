"""Roches de la Lanterne : fumée opaque du jeu (MeteorParticles_SmokeTrail).

Matériau Effects_VM_MeteorSmoke_mat, shader Outer Wilds/Particles/Cutoff (passe FORWARDBASE
lue dans le jeu, variante DIRECTIONAL + _NORMALMAP) :
- découpe, pas de transparence : le pixel reste si texture.a >= 1 - 0,99 x alpha ;
- albédo = texture x _Color (0,199 ; 0,133 ; 0,114) ; normales Effects_Smoke_n (x0,9) ;
- Soleil diffus + lumière qui traverse la fumée (dos au Soleil) ; pas d'émission.
Les bouffées écrivent la profondeur (cible des planètes), comme dans le jeu.
"""
import numpy as np, moderngl

TEX = "textures/"
COLOR = np.array([0.1985294, 0.1331315, 0.1138625]) ** 2.2    # _Color (gamma -> linéaire)
CUTOFF = 0.01
BUMP = 0.9

VERT = """#version 330
uniform mat4 VP; uniform vec3 camR, camU, camDir; uniform float camBack;
in vec2 corner;
in vec4 i0;   // position, taille
in vec4 i1;   // alpha, angle, vignette, -
out vec2 uv; out vec3 wp; out float tdepth; out float alpha; flat out float tile;
out vec3 bR; out vec3 bU;
void main() {
  float c = cos(i1.y), s = sin(i1.y);
  bR = camR * c + camU * s; bU = -camR * s + camU * c;       // repère de la vignette tournée
  vec3 w = i0.xyz + (bR * corner.x + bU * corner.y) * 0.5 * i0.w;
  uv = corner * 0.5 + 0.5; wp = w; alpha = i1.x; tile = i1.z;
  tdepth = dot(w, camDir) + camBack;
  gl_Position = VP * vec4(w, 1.0);
}
"""

FRAG = """#version 330
uniform sampler2D tMain, tBump;
uniform vec3 color, L_col, camDir;
uniform vec4 camEye;
uniform float cutoff, bump;
in vec2 uv; in vec3 wp; in float tdepth; in float alpha; flat in float tile;
in vec3 bR; in vec3 bU;
layout(location = 0) out vec4 outCol;
layout(location = 1) out float outT;
void main() {
  vec2 t = vec2((mod(tile, 4.0) + uv.x) * 0.25, 1.0 - (floor(tile / 4.0) + 1.0 - uv.y) * 0.25);
  vec4 m = texture(tMain, t);
  float a = clamp(alpha, 0.0, 1.0);
  float thr = cutoff * a + (1.0 - a);
  if (m.a - thr < 0.0 || m.a < 0.001) discard;
  vec4 nb = texture(tBump, t); nb.x *= nb.w;
  vec2 nxy = (nb.xy * 2.0 - 1.0) * bump;
  vec3 V = camEye.w > 0.5 ? normalize(camEye.xyz - wp) : -normalize(camDir);
  vec3 n = vec3(nxy, sqrt(max(0.0, 1.0 - dot(nxy, nxy))));
  vec3 N = normalize(bR * n.x + bU * n.y + V * n.z);
  vec3 L = normalize(-wp);                                     // Soleil à l'origine
  vec3 alb = m.rgb * color;
  float thick = 1.0 - thr;                                      // _ThicknessAlpha = _ThicknessScale = 1
  float back = clamp(dot(V, -L), 0.0, 1.0) * thick;             // lumière qui traverse
  vec3 col = alb * L_col * (max(dot(N, L), 0.0) + back);
  outCol = vec4(col, 1.0);
  outT = tdepth;
}
"""


class SmokePass:
    def __init__(self, ctx, tex):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
        self.n = 1024
        self.ibuf = ctx.buffer(reserve=self.n * 32, dynamic=True)
        corners = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
        self.vao = ctx.vertex_array(self.prog, [(corners, "2f", "corner"), (self.ibuf, "4f 4f/i", "i0", "i1")])
        self.tmain = tex(TEX + "Effects_Smoke_d_100.png", repeat=False)
        self.tbump = tex(TEX + "Effects_Smoke_n_887.png", srgb=False, repeat=False)

    def render(self, puffs, VP, fbo, cam, cam_back, cam_eye, light):
        if not puffs: return
        inst = np.array([[*p, s, a, ang, tile, 0.0] for p, s, a, ang, tile in puffs[:self.n]], "f4")
        self.ibuf.write(inst.tobytes())
        p = self.prog
        cr, cu, cd = cam
        p["VP"].write(VP.T.astype("f4").tobytes())
        p["camR"].value, p["camU"].value, p["camDir"].value = tuple(cr), tuple(cu), tuple(cd)
        p["camBack"].value = float(cam_back)
        if "camEye" in p: p["camEye"].value = tuple(cam_eye)
        p["color"].value = tuple(COLOR); p["cutoff"].value = CUTOFF; p["bump"].value = BUMP
        p["L_col"].value = tuple(light)
        self.tmain.use(0); self.tbump.use(1); p["tMain"].value = 0; p["tBump"].value = 1
        fbo.use()
        ctx = self.ctx
        ctx.enable(moderngl.DEPTH_TEST); ctx.disable(moderngl.BLEND); ctx.disable(moderngl.CULL_FACE)
        self.vao.render(moderngl.TRIANGLE_STRIP, instances=len(inst))
