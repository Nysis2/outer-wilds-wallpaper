#version 330
// « Particles/Cutoff » : opaque, la particule s'érode quand son alpha baisse
uniform sampler2D atlas;
uniform vec3 emission, albedo, light;
in vec2 uv; in float a; in float tdepth; in float life; flat in float frame;
layout(location = 0) out vec4 outCol;
layout(location = 1) out float outT;
void main() {
  vec2 tuv = (vec2(mod(frame, 4.0), floor(frame / 4.0)) + uv) * 0.25;
  float m = texture(atlas, tuv).a;
  if (m < 1.0 - a) discard;
  vec3 vcol = mix(vec3(1.0), vec3(0.157, 0.298, 0.561), life);
  outCol = vec4(emission + albedo * vcol * light * 0.5, 1.0);
  outT = tdepth;
}
