#version 330
// Shader « Sun/Solar Flare » du jeu : additif, deux faces, (N·V)² => surtout visible sur le bord
uniform sampler2D meshCol, meshT, maskTex, noiseTex;
uniform int hasMask;
uniform float age, alpha, cutoff, R, camBack;
uniform vec2 uvScroll;
uniform vec3 color, camDir;
uniform vec4 camEye;        // œil de la caméra (w = 1 en perspective, 0 = orthographique)

in vec3 wp; in vec3 wn; in vec2 uv; in vec4 vc; in float tdepth;
out vec4 outCol;
void main() {
  ivec2 px = ivec2(gl_FragCoord.xy);
  if (texelFetch(meshCol, px, 0).a > 0.5 && tdepth > texelFetch(meshT, px, 0).r) discard;   // derrière une planète
  vec3 D = camEye.w > 0.5 ? normalize(wp - camEye.xyz) : camDir;
  float b = dot(wp, D), disc = b * b - (dot(wp, wp) - R * R);
  if (disc > 0.0 && -b - sqrt(disc) < -R * 0.002) discard;                                    // derrière le Soleil
  float nv = dot(normalize(wn), -D);
  float m = hasMask == 1 ? texture(maskTex, uv).r : 1.0;
  float I = nv * nv * clamp(m - cutoff, 0.0, 1.0) * vc.r * vc.r * texture(noiseTex, uv + age * uvScroll).r * alpha;
  outCol = vec4(color * I, 0.0);
}
