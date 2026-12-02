#version 330
// Éclairs de Léviathe (CloudLightningGenerator) : lumières ponctuelles du jeu sous les
// nuages, appliquées comme la lumière différée d'Outer Wilds (Internal-DeferredShading
// personnalisé, matériau « translucide » n° 0) : diffus + transmission de shadeClouds,
// atténuation Unity 1/(1+25 x) ramenée à 0 entre 0,8 et 1 fois la portée.
// À concaténer : "#version 330\n" + ports.glsl + ce fichier (sans sa 1re ligne).
uniform sampler2D tMain, tO1, tO2, tO3, tX1, meshCol, meshT;
uniform vec4 ST_tMain, ST_tO1, ST_tO2, ST_tO3, ST_tX1;
uniform vec4 capParams, trans;     // _CapParams ; (_TransThickness, _TransAmbient, _TransPower, _TransDistortion)
uniform vec4 lPos[16];             // xyz monde, w = portée (monde)
uniform vec4 lCol[16];             // couleur linéaire × intensité
uniform int nL;
uniform vec3 camDir;
uniform vec4 camEye;        // œil de la caméra (w = 1 en perspective, 0 = orthographique)
uniform float T, depthEps;
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 lp; in float tdepth;
out vec4 outCol;

float unityAtten(float x) {        // _LightTextureB0 (x = d² / portée²)
  float a = 1.0 / (1.0 + 25.0 * x);
  return a * (1.0 - clamp((x - 0.64) / 0.36, 0.0, 1.0));
}

void main() {
  vec3 V = camEye.w > 0.5 ? normalize(camEye.xyz - wp) : -normalize(camDir);
  vec3 N = normalize(wn);
  if (dot(N, V) <= 0.0) discard;                                   // face cachée de la sphère
  ivec2 px = ivec2(gl_FragCoord.xy);
  if (texelFetch(meshCol, px, 0).a > 0.5 && tdepth > texelFetch(meshT, px, 0).r + depthEps) discard;  // quelque chose devant
  // albédo des nuages, exactement comme mesh_port.frag (mode 3)
  vec2 ub = (uv + ST_tO1.zw * T) * ST_tO1.xy;
  vec2 uo = (uv + ST_tO3.zw * T) * ST_tO3.xy;
  // hauteurs en sRGB dans le jeu, rampe en Clamp, calottes sans _CapTex_ST (génération 132)
  vec4 b = texture(tO1, ub); b.r = toLinear(b.rgb).r;
  float o = toLinear(texture(tO3, uo).rgb).r;
  float h = abs(b.r - o * (1.0 - b.a));
  vec2 hr = 0.5 / vec2(textureSize(tO2, 0));
  vec3 ramp = texA(tO2, clamp(vec2(h, h), hr, 1.0 - hr)).rgb;
  vec3 mainRGB = texA(tMain, stUV(uv, ST_tMain)).rgb;
  vec2 uN, uS; vec3 hemi = cloudsCapUV(lp, capParams, T, uN, uS);
  vec4 capN = texA(tX1, uN), capS = texA(tX1, uS);
  vec3 col = vec3(0.0);
  for (int i = 0; i < nL; i++) {
    vec3 d = lPos[i].xyz - wp;
    float x = dot(d, d) / (lPos[i].w * lPos[i].w);
    if (x >= 1.0) continue;
    vec3 L = d * inversesqrt(max(dot(d, d), 1e-6));
    col += shadeClouds(mainRGB, ramp, capN, capS, hemi, N, V, L, lCol[i].rgb * unityAtten(x),
                       trans.x, trans.y, trans.z, trans.w);
  }
  outCol = vec4(col, 0.0);
}
