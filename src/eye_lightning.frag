#version 330
// Éclairs de l'Œil (EyeLightningGenerator) et symbole (Eye of the Universe/Symbol).
// kind 0 : nuages (Cloud Wall) éclairés par les éclairs, lumière différée du jeu pour un
//          matériau « translucide » : diffus + spéculaire + albédo × épaisseur × sat(V·-L)
//          (épaisseur = GBuffer0.a = 30 h saturé ; _TransPower 1, _TransDistortion 0,
//          _TransAmbient 0) ; additif.
// kind 1 : symbole, passe de base (pas de soleil dans la scène : noir), alpha 0,25 × fondus.
// kind 2 : symbole, passe additive du jeu par lumière (diffus + spéculaire) × alpha.
// À concaténer : "#version 330\n" + ports.glsl + ce fichier (sans sa 1re ligne).
uniform int kind;
uniform sampler2D tO1, tO2, tO3, meshT;
uniform vec4 P0, P1, P2, P3;           // _WaveScaleMain, _WaveMovementMain, _WaveScaleMicro, _WaveMovementMicro
uniform vec2 fadeR;                    // fondu du bord du disque (comme mesh_port.frag mode 10)
uniform vec3 cloudCol;                 // _Color des nuages (linéaire)
uniform vec3 symCol;                   // _Color du symbole (linéaire) × 0,96
uniform vec3 symFade;                  // (_Color.a, _GeomFadeDist, _CameraFadeDist), en m monde
uniform vec4 lPos[24];                 // xyz monde, w = portée (monde)
uniform vec4 lCol[24];                 // couleur linéaire × intensité
uniform int nL;
uniform vec3 camDir;
uniform vec4 camEye;
uniform float camBack, T, scale;
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 lp; in float tdepth;
out vec4 outCol;

float unityAtten(float x) {            // _LightTextureB0 (x = d² / portée²)
  float a = 1.0 / (1.0 + 25.0 * x);
  return a * (1.0 - clamp((x - 0.64) / 0.36, 0.0, 1.0));
}

float wallH(sampler2D t, vec2 uv, vec4 WS, vec4 WM, float time) {   // = cloudWallH de mesh_port.frag
  float ph = sin(uv.x * WM.z * 6.28) + time * WS.z;
  vec4 w = 1.0 - min(abs(fract((ph + vec4(0.0, 1.0, 2.0, 3.0)) * 0.25) * 4.0 - 2.0), 1.0);
  w = mix(w, w * w * (3.0 - 2.0 * w), WM.w);
  vec4 hm = texture(t, uv / WS.x + WM.xy * time);
  return (dot(hm, w) - 0.5) * WS.y;
}

// diffus (Disney, rugosité 1) et spéculaire du Standard du jeu
void brdf(vec3 N, vec3 V, vec3 L, out float diff, out float spec) {
  float nl = clamp(dot(N, L), 0.0, 1.0), nv = abs(dot(N, V));
  vec3 H = normalize(L + V); float lh = clamp(dot(L, H), 0.0, 1.0);
  float fd90m1 = 2.0 * lh * lh - 0.5;
  diff = (1.0 + fd90m1 * pow(1.0 - nl, 5.0)) * (1.0 + fd90m1 * pow(max(1.0 - nv, 0.0), 5.0)) * nl;
  spec = nl * 0.5 / (nv + nl + 1e-5) * (0.04 + 0.96 * pow(1.0 - lh, 5.0));
}

void main() {
  vec3 V = camEye.w > 0.5 ? normalize(camEye.xyz - wp) : -normalize(camDir);
  vec3 N = normalize(wn);
  if (dot(N, V) < 0.0) N = -N;                       // dessinés des deux côtés, comme la passe opaque
  float sceneT = texelFetch(meshT, ivec2(gl_FragCoord.xy), 0).r;   // 0 = rien de dessiné
  if (kind == 0) {
    if (sceneT > 0.0 && tdepth > sceneT + 3.0 * scale) discard;     // quelque chose devant
    float fade = 1.0 - smoothstep(fadeR.x, fadeR.y, length(lp.xz));
    if (fade <= 0.0) discard;
    float hs = wallH(tO1, uv, P0, P1, T) + wallH(tO3, uv, P2, P3, T);
    float h = hs / (P0.y + P2.y) + 0.5;
    vec3 alb = texA(tO2, vec2(h, h)).rgb * cloudCol;
    float thick = clamp(30.0 * h, 0.0, 1.0);          // GBuffer0.a (8 bits)
    vec3 col = vec3(0.0);
    for (int i = 0; i < nL; i++) {
      vec3 d = lPos[i].xyz - wp;
      float x = dot(d, d) / (lPos[i].w * lPos[i].w);
      if (x >= 1.0) continue;
      vec3 L = d * inversesqrt(max(dot(d, d), 1e-6));
      vec3 Lc = lCol[i].rgb * unityAtten(x);
      float diff, spec; brdf(N, V, L, diff, spec);
      col += alb * Lc * (diff + thick * clamp(dot(V, -L), 0.0, 1.0)) + Lc * spec;
    }
    col *= fade * fade;
    if (any(isnan(col)) || any(isinf(col))) col = vec3(0.0);
    outCol = vec4(col, 0.0); return;
  }
  // symbole : fondu de géométrie (jeu : sat((profondeur scène - profondeur fragment) / _GeomFadeDist),
  // _GeomFadeDist < 0 -> visible seulement derrière ce qui est déjà dessiné) et fondu caméra
  if (sceneT <= 0.0) discard;
  float a = symFade.x * clamp((sceneT - tdepth) / symFade.y, 0.0, 1.0);
  float camZ = camEye.w > 0.5 ? dot(wp - camEye.xyz, normalize(camDir)) : 1e9;
  a *= clamp(camZ / symFade.z, 0.0, 1.0);
  if (a <= 0.0) discard;
  if (kind == 1) { outCol = vec4(0.0, 0.0, 0.0, a); return; }
  vec3 col = vec3(0.0);
  for (int i = 0; i < nL; i++) {
    vec3 d = lPos[i].xyz - wp;
    float x = dot(d, d) / (lPos[i].w * lPos[i].w);
    if (x >= 1.0) continue;
    vec3 L = d * inversesqrt(max(dot(d, d), 1e-6));
    vec3 Lc = lCol[i].rgb * unityAtten(x);
    float diff, spec; brdf(N, V, L, diff, spec);
    col += symCol * Lc * diff + Lc * spec;
  }
  if (any(isnan(col)) || any(isinf(col))) col = vec3(0.0);
  outCol = vec4(col * a, 0.0);
}
