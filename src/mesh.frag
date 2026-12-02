#version 330
// Versions simplifiées des matériaux du jeu (Standard, terrains mélangés par
// couleur de sommet, fragments de géode de Cave-Creuse, nuages de Léviathe,
// sphère de lave, comète, glacier).
uniform int mode;
uniform sampler2D tMain, tBump, tEmis, tO1, tO2, tO3;
uniform vec4 tMainST, tBumpST, tEmisST, tO1ST, tO2ST, tO3ST;
uniform vec4 color, emission, c1, c2, c3;
uniform int hasBump, hasEmisMap, vcAlbedo, nOverlays;
uniform vec3 L_col;     // couleur * intensité du Soleil
uniform vec3 center;    // centre de l'astre
uniform float T;
in vec3 wp; in vec3 wn; in vec4 wt; in vec2 uv; in vec4 vc; in float tdepth; in vec3 lp;
layout(location = 0) out vec4 outCol;
layout(location = 1) out float outT;

vec2 st(vec2 u, vec4 s) { return u * s.xy + s.zw; }
vec3 unpackN(vec4 p) {           // UnpackNormal de Unity (RG ou AG)
  p.x *= p.w;
  vec3 n; n.xy = p.xy * 2.0 - 1.0; n.z = sqrt(max(0.0, 1.0 - dot(n.xy, n.xy)));
  return n;
}
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
  vec3 N = normalize(wn);
  if (!gl_FrontFacing) N = -N;
  if (hasBump == 1) {
    vec3 Tn = normalize(wt.xyz - N * dot(N, wt.xyz));
    vec3 B = cross(N, Tn) * (wt.w < 0.0 ? -1.0 : 1.0);
    vec3 tn = unpackN(texture(tBump, st(uv, tBumpST)));
    N = normalize(mat3(Tn, B, N) * vec3(tn.xy * 0.7, tn.z));
  }
  vec3 L = normalize(-wp);                      // le Soleil est à l'origine
  vec3 radial = normalize(wp - center);
  vec4 tm = texture(tMain, st(uv, tMainST));
  vec3 alb = tm.rgb * color.rgb;
  vec3 emis = vec3(0.0);
  float wrap = 0.1;

  if (mode == 0) {                                    // Standard
    if (vcAlbedo == 1) alb *= vc.rgb;
    emis = emission.rgb * (hasEmisMap == 1 ? texture(tEmis, st(uv, tEmisST)).rgb : vec3(1.0));
  } else if (mode == 1) {                             // terrain mélangé (couleur de sommet)
    vec3 o1 = texture(tO1, st(uv, tO1ST)).rgb * c1.rgb;
    vec3 o2 = texture(tO2, st(uv, tO2ST)).rgb * c2.rgb;
    vec3 o3 = texture(tO3, st(uv, tO3ST)).rgb * c3.rgb;
    alb = mix(alb, o1, smoothstep(0.3, 0.7, vc.r));
    alb = mix(alb, o2, smoothstep(0.3, 0.7, vc.g));
    if (nOverlays > 2) alb = mix(alb, o3, smoothstep(0.3, 0.7, vc.b));
  } else if (mode == 2) {                             // fragment de géode
    float up = dot(normalize(wn), radial);
    vec3 surf = texture(tO1, st(uv, tO1ST)).rgb * c1.rgb * 2.2;
    vec3 side = alb * vec3(0.32, 0.30, 0.42);
    alb = mix(side, surf, smoothstep(0.35, 0.65, up));
    if (up < -0.2) {                                  // face intérieure : cristaux
      alb = vec3(0.16, 0.1, 0.22) + c2.rgb * 0.5 * smoothstep(0.6, 0.9, luma(tm.rgb));
      emis = vec3(0.09, 0.03, 0.10) * smoothstep(0.5, 0.9, luma(tm.rgb));
    }
  } else if (mode == 3) {                             // nuages (Léviathe, Lune quantique)
    vec3 d = normalize(lp);
    float u = atan(d.z, d.x) / 6.2831853 + 0.5, v = acos(clamp(d.y, -1.0, 1.0)) / 3.14159265;
    float hb = texture(tO1, st(uv, tO1ST)).r;
    float ho = texture(tO3, st(uv + vec2(T * 0.0004, 0.0), tO3ST)).r;
    float hgt = clamp(hb * 0.75 + ho * 0.35 - 0.05, 0.0, 1.0);
    alb = texture(tO2, vec2(0.5, hgt)).rgb * (0.75 + 0.5 * tm.r);
    wrap = 0.35;
  } else if (mode == 4) {                             // lave
    float flow = texture(tO1, vec2(uv.x + T * 0.002, uv.y)).b;
    float n = luma(tm.rgb);
    alb *= 0.25;
    emis = emission.rgb * (0.35 + 0.9 * smoothstep(0.25, 0.75, flow * 0.6 + n * 0.6));
  } else if (mode == 5) {                             // comète
    vec3 snow = texture(tO1, st(uv, tO1ST)).rgb * c1.rgb * 2.0;
    alb = mix(alb * 0.9, snow, smoothstep(0.2, 0.6, dot(normalize(wn), radial)));
    emis = c2.rgb * 0.06;
  } else if (mode == 6) {                             // glacier (angle)
    vec3 snow = texture(tO1, st(uv, tO1ST)).rgb * c1.rgb;
    alb = mix(alb, snow, smoothstep(0.3, 0.7, dot(normalize(wn), radial)));
    emis = emission.rgb * 0.3;
  } else if (mode == 7) {                             // non éclairé
    outCol = vec4(color.rgb, 1.0); outT = tdepth; return;
  }
  float ndl = max((dot(N, L) + wrap) / (1.0 + wrap), 0.0);
  vec3 c = alb * (L_col * ndl * 1.1 + vec3(0.02, 0.022, 0.03)) + emis;
  outCol = vec4(c, 1.0);
  outT = tdepth;
}
