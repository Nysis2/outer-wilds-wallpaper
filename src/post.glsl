// ---- BLOOM_DOWN : réduction 13 points (+ seuil doux au premier niveau) ----
#version 330
uniform sampler2D src;
uniform vec2 texel;             // taille d'un texel de src
uniform int prefilter;
uniform float threshold, knee;
in vec2 v_uv; out vec4 o;
vec3 s(vec2 d) { return texture(src, v_uv + d * texel).rgb; }
void main() {
  vec3 c = (s(vec2(-1,-1)) + s(vec2(1,-1)) + s(vec2(-1,1)) + s(vec2(1,1))) * 0.125
         + (s(vec2(-2,-2)) + s(vec2(2,-2)) + s(vec2(-2,2)) + s(vec2(2,2))) * 0.03125
         + (s(vec2(0,-2)) + s(vec2(-2,0)) + s(vec2(2,0)) + s(vec2(0,2))) * 0.0625
         + s(vec2(0)) * 0.125;
  if (prefilter == 1) {
    c = min(c, vec3(65000.0));
    float br = max(c.r, max(c.g, c.b));
    float soft = clamp(br - threshold + knee, 0.0, 2.0 * knee);
    soft = soft * soft / (4.0 * knee + 1e-5);
    c *= max(soft, br - threshold) / max(br, 1e-5);
  }
  o = vec4(c, 1.0);
}
// ---- BLOOM_UP : niveau courant + niveau plus petit agrandi (filtre en tente) ----
#version 330
uniform sampler2D src, base;
uniform vec2 texel;
in vec2 v_uv; out vec4 o;
void main() {
  vec3 c = vec3(0.0);
  c += texture(src, v_uv + texel * vec2(-1,-1)).rgb + texture(src, v_uv + texel * vec2(1,-1)).rgb
     + texture(src, v_uv + texel * vec2(-1, 1)).rgb + texture(src, v_uv + texel * vec2(1, 1)).rgb;
  c += 2.0 * (texture(src, v_uv + texel * vec2(0,-1)).rgb + texture(src, v_uv + texel * vec2(0,1)).rgb
     + texture(src, v_uv + texel * vec2(-1,0)).rgb + texture(src, v_uv + texel * vec2(1,0)).rgb);
  c += 4.0 * texture(src, v_uv).rgb;
  o = vec4(texture(base, v_uv).rgb + c / 16.0, 1.0);
}
// ---- RESOLVE : moyenne des SS_N x SS_N pixels internes (suréchantillonnage), en linéaire ----
#version 330
uniform sampler2D src;
out vec4 o;
void main() {
  ivec2 b = ivec2(gl_FragCoord.xy) * SS_N;
  vec3 c = vec3(0.0);
  for (int j = 0; j < SS_N; j++)
    for (int i = 0; i < SS_N; i++)
      c += texelFetch(src, b + ivec2(i, j), 0).rgb;
  o = vec4(c / float(SS_N * SS_N), 1.0);
}
// ---- FINAL : image linéaire + 0,5 × bloom, écrêtage par canal (le jeu n'a pas de tonemapping), sRGB ----
#version 330
uniform sampler2D hdr, bloom;
uniform vec2 margin, full;      // marge (px) et taille interne
uniform float intensity, fade, T;
// Clignement (masque des paupières du jeu, variante EYEMASK du « Uber Shader » de la
// caméra du joueur) : eyeSet = (ouverture, blendWidth, x de ce panneau dans le panorama),
// eyeFull = taille du panorama ; texture étirée sur tout le panorama
uniform sampler2D eyeMask;
uniform vec3 eyeSet;
uniform vec2 eyeFull;
out vec4 o;
float h21(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main() {
  vec2 p = gl_FragCoord.xy + margin;
  vec3 c = texelFetch(hdr, ivec2(p), 0).rgb + intensity * texture(bloom, p / full).rgb;
  c = clamp(c * fade, 0.0, 1.0);
  c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  if (eyeSet.x < 1.0) {   // le jeu est en espace gamma : le masque s'applique sur le sRGB
    vec3 m = texture(eyeMask, vec2((gl_FragCoord.x + eyeSet.z) / eyeFull.x, gl_FragCoord.y / eyeFull.y)).rgb;
    float thr = (1.0 - eyeSet.x) * (1.0 + eyeSet.y) - eyeSet.y;
    c *= clamp((m - thr) / eyeSet.y, 0.0, 1.0);
  }
  c += (h21(gl_FragCoord.xy + fract(T) * 91.0) - 0.5) / 255.0;   // anti-bandes
  o = vec4(c, 1.0);
}
