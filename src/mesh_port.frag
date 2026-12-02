#version 330
// Remplaçant de mesh.frag : matériaux opaques portés depuis le jeu.
// À concaténer : "#version 330\n" + ports.glsl + ce fichier (sans sa 1re ligne),
// voir ports_bind.py (Python) pour le remplissage des uniformes par matériau.
// Sortie : couleur LINÉAIRE HDR (composite.frag doit faire pow(c,1/2.2)).
uniform int mode;          // 0 standard 1 vcblend 2 geode 3 clouds 4 lava 5 comet 6 glacier 7 unlit 8 thsurface 9 sandcolumn 10 cloudwall
uniform int flags;         // bits : 1 vcAlbedo, 2 vcOcclusion, 4 bump, 8 metalMap, 16 emission, 32 smoothFromAlbedoA, 64 detailX2, 128 4 overlays
uniform sampler2D tMain, tBump, tEmis, tMetal, tO1, tO2, tO3, tB1, tB2, tB3, tX1, tX2;
uniform vec4 ST[12];       // _ST de chaque texture, même ordre que les samplers
uniform vec4 C[4];         // couleurs (cf. ports_bind.py)
uniform vec4 P[6];         // paramètres flottants (cf. ports_bind.py)
uniform vec3 L_col;        // Soleil (valeurs « gamma » de sim.py)
uniform vec3 center;       // centre de l'astre
uniform float bodyScale;   // sim.SCALE_OF[body]
uniform vec3 camDir;
uniform vec4 camEye;        // œil de la caméra (w = 1 en perspective, 0 = orthographique)
uniform float T;           // temps (s), sert de _Time.y
uniform float vis;        // 1 = normal ; 0 = occulté (silhouette noire : l'Inconnu sous son champ d'occultation)
uniform vec3 lightDir;    // (0,0,0) = vers le Soleil ; sinon direction imposée (satellite, écart voulu)
uniform float rim;        // liseré de lumière sur les contours (lance-sondes plus lisible, nico) ; 0 = jeu
uniform vec2 matTweak;    // (facteur métal, gain d'albédo) ; (1,1) = jeu ; l'Inconnu : plus visible (nico)
uniform vec3 ambient;      // jeu : 0 ; mettre ~0.003 pour garder un soupçon de face nocturne
uniform float cut;         // fondu par tramage (0 = plein, 1 = invisible) : vaisseau dans les nuages
in vec3 wp; in vec3 wn; in vec4 wt; in vec2 uv; in vec4 vc; in float tdepth; in vec3 lp; in float angleDot;
layout(location = 0) out vec4 outCol;
layout(location = 1) out float outT;

bool F(int b) { return (flags & b) != 0; }

// Cloud Wall (Œil de l'univers) : une carte de hauteur, 4 phases qui se relaient
// (WS = _WaveScale : x échelle uv, y amplitude, z vitesse de relais ; WM = _WaveMovement :
// xy défilement, z ondulation le long de u, w lissage des poids)
float cloudWallH(sampler2D t, vec2 uv, vec4 WS, vec4 WM, float time) {
  float ph = sin(uv.x * WM.z * 6.28) + time * WS.z;
  vec4 w = 1.0 - min(abs(fract((ph + vec4(0.0, 1.0, 2.0, 3.0)) * 0.25) * 4.0 - 2.0), 1.0);
  w = mix(w, w * w * (3.0 - 2.0 * w), WM.w);
  vec4 hm = texture(t, uv / WS.x + WM.xy * time);
  return (dot(hm, w) - 0.5) * WS.y;
}

void main() {
  if (cut > 0.0) {                                   // tramage 4x4 (Bayer) ; lissé par le suréchantillonnage
    ivec2 q = ivec2(gl_FragCoord.xy) & 3;
    int b4[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
    if ((float(b4[q.y * 4 + q.x]) + 0.5) / 16.0 < cut) discard;
  }
  vec3 N0 = normalize(wn);
  if (!gl_FrontFacing) N0 = -N0;
  vec3 V = camEye.w > 0.5 ? normalize(camEye.xyz - wp) : -normalize(camDir);
  vec3 L = dot(lightDir, lightDir) > 0.0 ? normalize(lightDir) : normalize(-wp);
  vec3 Lc = L_col;                  // sim.py donne déjà une lumière linéaire
  vec3 col;

  if (mode == 7) {                                   // Unlit/Color
    outCol = vec4(toLinear(C[0].rgb) * vis, 1.0); outT = tdepth; return;
  }
  if (mode == 3) {                                   // Cloud Layer Top
    vec2 ub = (uv + ST[4].zw * T) * ST[4].xy;        // _BaseHeightTex (zw = vitesse)
    vec2 uo = (uv + ST[6].zw * T) * ST[6].xy;        // _OverlayHeightTex
    // Textures de hauteur importées en sRGB dans le jeu (m_ColorSpace = 1) :
    // la carte les remet en linéaire avant le calcul (alpha non concerné).
    vec4 b = texture(tO1, ub); b.r = toLinear(b.rgb).r;
    float o = toLinear(texture(tO3, uo).rgb).r;
    float h = abs(b.r - o * (1.0 - b.a));
    // _RampTex est en Clamp dans le jeu (notre chargeur met Repeat) : sinon les
    // bords des bandes (h ~ 0) prennent la couleur de l'autre bout -> pointillés.
    vec2 hr = 0.5 / vec2(textureSize(tO2, 0));
    vec3 ramp = texA(tO2, clamp(vec2(h, h), hr, 1.0 - hr)).rgb;
    vec3 mainRGB = texA(tMain, stUV(uv, ST[0])).rgb;
    // Calottes : le shader du jeu n'a pas de _CapTex_ST (uv = rot(xz/_CapParams.x)*.5+.5 brut)
    vec2 uN, uS; vec3 hemi = cloudsCapUV(lp, P[0], T, uN, uS);
    vec4 capN = texA(tX1, uN), capS = texA(tX1, uS);
    col = shadeClouds(mainRGB, ramp, capN, capS, hemi, N0, V, L, Lc, P[1].x, P[1].y, P[1].z, P[1].w);
    outCol = vec4(col * vis, 1.0); outT = tdepth; return;
  }
  if (mode == 10) {                                  // Œil de l'univers : Cloud Wall
    // Port de la passe DEFERRED du jeu : deux cartes de hauteur qui défilent, chacune
    // mélangée sur ses 4 canaux par des poids triangulaires décalés dans le temps
    // (fondu sans couture), puis hauteur -> _ColorRamp (en Repeat comme dans le jeu).
    // Non porté : le léger gonflement des sommets le long de la normale (±15 m).
    float hs = cloudWallH(tO1, uv, P[0], P[1], T) + cloudWallH(tO3, uv, P[2], P[3], T);
    float h = hs / (P[0].y + P[2].y) + 0.5;
    vec3 alb = texA(tO2, vec2(h, h)).rgb * toLinear(C[0].rgb);
    // Light_CloudEdge du jeu : projecteur 750 m au-dessus du centre, portée C[1].w ; atténuation
    // Unity 1/(1+25x) ramenée à 1 au centre du disque (P[5].rgb = éclairement au centre)
    vec3 dl = center + P[4].xyz * bodyScale - wp;
    float xr = dot(dl, dl) / (C[1].w * C[1].w * bodyScale * bodyScale);
    float x0 = dot(P[4].xyz, P[4].xyz) / (C[1].w * C[1].w);
    float att = (1.0 + 25.0 * x0) / (1.0 + 25.0 * xr) * (1.0 - clamp((xr - 0.64) / 0.36, 0.0, 1.0));
    col = shadeClouds(vec3(1.0 / CS_DOUBLE), alb, vec4(0.0), vec4(0.0), vec3(0.0), N0, V,
                      normalize(dl), P[5].rgb * att, 0.0, 0.0, 1.0, 0.0);
    col += alb * C[1].rgb;                           // fond violet (AmbientLight_EYE)
    // Bord du disque : le maillage du jeu s'arrête sur un contour carré (jamais vu en
    // jeu, on est toujours au centre) ; écart : fondu vers le noir puis rien au-delà
    float fade = 1.0 - smoothstep(P[4].w, P[5].w, length(lp.xz));
    if (fade <= 0.0) discard;
    col *= fade * fade;
    if (any(isnan(col)) || any(isinf(col))) col = vec3(0.0);
    outCol = vec4(col * vis, 1.0); outT = tdepth; return;
  }
  if (mode == 4) {                                   // Lava Sphere
    vec3 d = normalize(lp);
    vec3 data = textureLod(tO1, lavaSphereUV(d), 0.0).rgb;
    float dist = length(wp - center) / bodyScale;
    col = shadeLava(tMain, ST[0], tBump, P[0].x, data, dist, uv, T,
                    P[0].y, P[0].z, P[0].w, P[1].x, P[1].y, P[1].z, P[1].w,
                    C[0], C[1].rgb, N0, wt, V, L, Lc, P[2].x);
    col = min(col, vec3(1.4));                       // lave : à peine au-dessus du seuil du bloom (halo discret, nico 28/10)
    outCol = vec4(col * vis, 1.0); outT = tdepth; return;
  }

  Surf s;
  if (mode == 1) {                                   // Vertex Color 3x/4x
    s = portVCBlend(F(128) ? 3 : 2,
        texA(tMain, stUV(uv, ST[0])), texA(tO1, stUV(uv, ST[4])), texA(tO2, stUV(uv, ST[5])), texA(tO3, stUV(uv, ST[6])),
        C[0], C[1], C[2], C[3], P[0], P[1],
        texture(tBump, stUV(uv, ST[0])), texture(tB1, stUV(uv, ST[4])), texture(tB2, stUV(uv, ST[5])), texture(tB3, stUV(uv, ST[6])),
        P[2], vc, F(2), N0, wt);
  } else if (mode == 8) {                            // Timber Hearth/Surface
    s = portTHSurface(texA(tMain, stUV(uv, ST[0])), texA(tO1, stUV(uv, ST[4])), texA(tO2, stUV(uv, ST[5])),
        texA(tX1, stUV(uv, ST[10])), texA(tO3, stUV(uv, ST[6])),
        C[0], C[1], C[2], C[3], P[0], P[1],
        texture(tBump, stUV(uv, ST[0])), texture(tB1, stUV(uv, ST[4])), texture(tB2, stUV(uv, ST[5])), texture(tB3, stUV(uv, ST[6])),
        P[2], vc, N0, wt);
  } else if (mode == 2) {                            // Geode Fragment
    s = portGeode(texA(tMain, stUV(uv, ST[0])), texA(tO1, stUV(uv, ST[4])), C[0], C[1], P[0].x, P[0].y,
        P[1].xyz, texture(tBump, stUV(uv, ST[1])), texture(tB1, stUV(uv, ST[7])), texture(tB2, stUV(uv, ST[8])),
        P[2].xyz, vc, N0, wt);
  } else if (mode == 5) {                            // Comet/Proxy
    float ice;
    s = portComet(texA(tMain, stUV(uv, ST[0])), texA(tO1, stUV(uv, ST[4])), C[0], C[1], P[0].x, P[0].y, P[1].xyz,
        texture(tBump, stUV(uv, ST[0])), texture(tB1, stUV(uv, ST[7])), texture(tB2, stUV(uv, ST[4])), P[2].xyz,
        vc, N0, wt, ice);
    // glace : réflectance colorée (_OW_BRDFSpecColorArray[3] inconnu -> _SpecColor du matériau)
    col = owBRDF(s.albedo, 0.0, s.smth, s.occl, s.N, V, L, Lc, ambient);
    col = mix(col, owBRDF(toLinear(C[2].rgb) * 0.6, 1.0, s.smth, s.occl, s.N, V, L, Lc, ambient) + s.albedo * 0.0, ice * 0.5);
    outCol = vec4(col * vis, 1.0); outT = tdepth; return;
  } else if (mode == 6) {                            // Angle+Altitude
    float ang = angleDot;                           // calculé dans mesh_port.vert comme le jeu
    s = portGlacier(texA(tMain, stUV(uv, ST[0])), texA(tO1, stUV(uv, ST[4])), C[0], C[1],
        P[0].x, P[0].y, P[0].z, ang, texture(tBump, stUV(uv, ST[0])), texture(tB1, stUV(uv, ST[4])),
        P[1].xy, P[1].zw, texture(tMetal, stUV(uv, ST[0])), texture(tX1, stUV(uv, ST[4])), F(8), N0, wt);
  } else if (mode == 9) {                            // Sand Column (simplifiée)
    vec2 u2 = uv * ST[0].xy + ST[0].zw * T;
    float n = texture(tMain, u2).r;
    s.albedo = toLinear(C[0].rgb) * (0.85 + 0.3 * n);
    s.N = N0; s.smth = P[0].x; s.metal = 0.0; s.occl = 1.0; s.emission = vec3(0.0);
  } else {                                           // Standard et variantes
    vec4 mainT = texA(tMain, stUV(uv, ST[0]));
    s = portStandard(mainT, C[0], vc, F(1), F(2), F(4), texture(tBump, stUV(uv, ST[1])), P[0].x, N0, wt,
        F(8), texture(tMetal, stUV(uv, ST[3])), P[0].y, P[0].z, P[0].w, F(32), F(16),
        texA(tEmis, stUV(uv, ST[2])).rgb, C[1].rgb, F(64), texA(tX1, stUV(uv, ST[10])).rgb);
  }
  s.metal *= matTweak.x; s.albedo *= matTweak.y;
  col = owBRDF(s.albedo, s.metal, s.smth, s.occl, s.N, V, L, Lc, ambient) + s.emission;
  if (rim > 0.0) col += vec3(1.0, 0.86, 0.66) * rim * pow(1.0 - clamp(abs(dot(N0, V)), 0.0, 1.0), 2.5);   // normale lisse : celle du relief mouchetait
  // normales/tangentes dégénérées -> NaN que le flou lumineux étale en grosse tache blanche
  if (any(isnan(col)) || any(isinf(col))) col = vec3(0.0);
  outCol = vec4(col * vis, 1.0);
  outT = tdepth;
}
