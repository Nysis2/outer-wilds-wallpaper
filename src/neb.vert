#version 330
// Nuage bleu de la supernova : quads face caméra, un par particule
uniform mat4 VP;
uniform vec3 camR, camU, camDir;
uniform float camBack;
in vec2 corner;                 // -1..1
in vec4 inst0;                  // position (xyz), taille
in vec4 inst1;                  // angle, vignette, alpha, âge 0..1
out vec2 uv; out float a; out float tdepth; out float life; flat out float frame;
void main() {
  float c = cos(inst1.x), s = sin(inst1.x);
  vec2 q = vec2(c * corner.x - s * corner.y, s * corner.x + c * corner.y) * 0.5 * inst0.w;
  vec3 w = inst0.xyz + camR * q.x + camU * q.y;
  uv = corner * 0.5 + 0.5; a = inst1.z; frame = inst1.y; life = inst1.w;
  tdepth = dot(w, camDir) + camBack;
  gl_Position = VP * vec4(w, 1.0);
}
