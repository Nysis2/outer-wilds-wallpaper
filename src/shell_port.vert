#version 330
uniform mat4 MVP; uniform mat4 M; uniform vec3 camDir; uniform float camBack;
uniform float noiseMag;    // Flame : déplacement des sommets (0 sinon)
uniform float noiseSpeed; uniform float T;
uniform sampler2D tNoise;
in vec3 pos; in vec3 nrm; in vec2 uv0; in vec4 col;
out vec3 wp; out vec3 wn; out vec2 uv; out vec4 vc; out float tdepth;
void main() {
  vec3 p = pos;
  if (noiseMag != 0.0) {
    vec3 n = textureLod(tNoise, vec2(uv0.x, uv0.y + T * noiseSpeed), 0.0).rgb * 2.0 - 1.0;
    p += n * noiseMag * col.a;
  }
  vec4 w = M * vec4(p, 1.0);
  wp = w.xyz; wn = normalize(mat3(M) * nrm); uv = uv0; vc = col;
  tdepth = dot(w.xyz, camDir) + camBack;
  gl_Position = MVP * vec4(p, 1.0);
}
