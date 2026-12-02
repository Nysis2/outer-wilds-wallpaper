#version 330
uniform mat4 MVP;
uniform mat4 M;
uniform vec3 camDir;
uniform float camBack;
in vec3 pos; in vec3 nrm; in vec2 uv0; in vec4 col; in vec4 tan;
out vec3 wp; out vec3 wn; out vec4 wt; out vec2 uv; out vec4 vc; out float tdepth; out vec3 lp;
void main() {
  vec4 w = M * vec4(pos, 1.0);
  wp = w.xyz;
  lp = pos;
  mat3 N = mat3(M);
  wn = normalize(N * nrm);
  wt = vec4(normalize(N * tan.xyz), tan.w);
  uv = uv0; vc = col;
  tdepth = dot(w.xyz, camDir) + camBack;
  gl_Position = MVP * vec4(pos, 1.0);
}
