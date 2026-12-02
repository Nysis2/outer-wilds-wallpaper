#version 330
// Éruptions solaires : vrais maillages du jeu (dôme, boucle, filament)
uniform mat4 MVP;
uniform mat4 M;
uniform vec3 camDir;
uniform float camBack;
in vec3 pos; in vec3 nrm; in vec2 uv0; in vec4 col;
out vec3 wp; out vec3 wn; out vec2 uv; out vec4 vc; out float tdepth;
void main() {
  vec4 w = M * vec4(pos, 1.0);
  wp = w.xyz;
  wn = normalize(mat3(M) * nrm);
  uv = uv0; vc = col / 255.0;           // couleurs de sommet 0–255 dans ces maillages
  tdepth = dot(w.xyz, camDir) + camBack;
  gl_Position = MVP * vec4(pos, 1.0);
}
