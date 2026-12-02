#version 330
// Œil de l'univers : nuages (CloudLayer) et symbole redessinés après la passe opaque
uniform mat4 MVP;
uniform mat4 M;
uniform vec3 camDir;
uniform float camBack;
in vec3 pos; in vec3 nrm; in vec2 uv0;
out vec3 wp; out vec3 wn; out vec2 uv; out vec3 lp; out float tdepth;
void main() {
  vec4 w = M * vec4(pos, 1.0);
  wp = w.xyz; lp = (M * vec4(pos, 0.0)).xyz; uv = uv0;
  wn = normalize(mat3(M) * nrm);
  tdepth = dot(w.xyz, camDir) + camBack;
  gl_Position = MVP * vec4(pos, 1.0);
}
