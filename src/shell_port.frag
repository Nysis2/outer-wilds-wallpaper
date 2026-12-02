#version 330
// Passe « coquilles » : atmosphères, brouillards, effets transparents.
// À concaténer comme mesh_port.frag (#version + ports.glsl + ce fichier).
// Dessiné APRÈS les opaques, dans un framebuffer qui n'a QUE la couleur
// (col_tex) + le tampon de profondeur (test sans écriture), et qui lit la
// profondeur linéaire des opaques (dep_tex) en texture.
uniform int kind;          // 0 Atmosphere(Low) 1 Atmosphere Glow(Low) 2 Fog(Far) 3 Volumetric Light 4 Flame
uniform vec3 center; uniform float bodyScale; uniform vec3 camDir; uniform float camBack;
uniform vec3 L_col; uniform float T;
uniform sampler2D depT;    // dep_tex (profondeur linéaire des opaques, 0 = ciel)
uniform sampler2D tA, tB;  // fog : LUT + rampe ; volumétrique/flamme : _MainTex + _MaskTex
uniform vec4 stA, stB;
uniform vec4 C0;           // _SkyColor / _Tint / _Color
uniform vec4 Q0, Q1;       // paramètres (cf. ports_bind.py)
uniform int hasRamp;
uniform int fogOnSky;      // 1 = brouillard aussi hors de la silhouette (voir specs)
uniform vec4 camEye;        // œil de la caméra (w = 1 en perspective, 0 = orthographique)
uniform float flameGain;  // flammes du vaisseau : moins vives quand il est agrandi
uniform float sunR;        // rayon du Soleil (0 = éteint) : rien de ce qui est derrière ne doit se voir

in vec3 wp; in vec3 wn; in vec2 uv; in vec4 vc; in float tdepth;
layout(location = 0) out vec4 outCol;

void main() {
  vec3 D = camEye.w > 0.5 ? normalize(wp - camEye.xyz) : normalize(camDir);
  float zr = dot(D, normalize(camDir));             // profondeur par mètre de rayon (1 en orthographique)
  if (sunR > 0.0) {                                 // le Soleil (au centre) est-il devant ce point ?
    // seulement entre la caméra et le point : en perspective, un Soleil situé
    // derrière la caméra ne cache rien (sinon croissants noirs dans les halos)
    float camDist = camEye.w > 0.5 ? length(wp - camEye.xyz) : 1e30;
    float b = dot(wp, D), c = dot(wp, wp) - sunR * sunR, disc = b * b - c;
    if (disc > 0.0) {
      float s = sqrt(disc);
      if (-b - s < 0.0 && -b + s > -camDist) discard;
    }
  }
  vec3 o = (wp - center) / bodyScale;              // repère de l'astre, mètres du jeu
  vec3 Ls = normalize(-center);                    // Soleil à l'origine
  float dep = texelFetch(depT, ivec2(gl_FragCoord.xy), 0).r;
  float tScene = dep > 0.0 ? (dep - tdepth) / zr / bodyScale : 1e9;   // le long du rayon, depuis o
  vec3 Lc = L_col;                  // sim.py donne déjà une lumière linéaire
  // le jeu n’utilise PAS la lumière dans ces shaders (_SunIntensity = 1) ; on suit
  // seulement les variations du Soleil (géante rouge, mort) : 1.0 au début de boucle
  float sunI = dot(Lc, vec3(0.3333)) / 0.707;

  if (kind == 0 || kind == 1) {
    vec3 c = owAtmosphere(o, D, Ls, toLinear(C0.rgb), Q0.x, Q0.y, Q0.z, Q0.w, Q1.x, Q1.y * sunI, kind == 1);
    outCol = vec4(c, 0.0);                          // blend One One (alpha conservé)

  } else if (kind == 2) {
    if (fogOnSky == 0 && dep <= 0.0) discard;
    vec3 Cdir = camEye.w > 0.5 ? normalize(camEye.xyz - center) : -D;   // orthographique : caméra à l'infini
    vec4 f = owFogFar(tA, tB, hasRamp == 1, o, D, tScene, Ls, Q0.x, Q0.y, Q0.z, C0, Q0.w, Cdir);
    f.rgb *= sunI;                                  // la rampe est une couleur « éclairée »
    // Écart (nico, 08/11) : vu de loin, ce brouillard (fait pour être vu de près dans le jeu)
    // teintait toute la planète en bleu (Âtrebois) ; ×0,3, le halo (atmosphère) reste
    // et seulement côté jour : le jeu ne l'éclaire pas, il luisait en bleu sur la face de nuit
    float day = smoothstep(-0.15, 0.35, dot(normalize(o), Ls));
    f.a *= 0.3 * mix(0.1, 1.0, day);
    outCol = vec4(f.rgb * f.a, f.a);                // prémultiplié : blend One OneMinusSrcAlpha
  } else if (kind == 3) {
    if (dep <= 0.0) discard;                        // brume de Sombronces : seulement dans les trouées, pas en halo
    vec4 m = texA(tA, stUV(uv, stA));
    vec3 V = -D;
    float gap = dep > 0.0 ? (tdepth - dep) / zr : 1e9;   // distance devant la géométrie (m monde)
    outCol = vec4(owVolumetricLight(m, C0, vc, wn, V, Q0.x, gap, Q0.y * bodyScale), 0.0);
  } else {
    vec4 m = texA(tA, stUV(uv, stA));
    float mask = texture(tB, uv * stB.xy + stB.zw * T).a;
    float gap = dep > 0.0 ? (tdepth - dep) / zr : 1e9;
    vec4 f = owFlame(m, mask, C0, Q0.x, dot(normalize(wn), -D), gap, Q0.y * bodyScale);
    outCol = vec4(f.rgb * f.a * flameGain, 0.0);    // blend SrcAlpha One (prémultiplié ici)
  }
}
