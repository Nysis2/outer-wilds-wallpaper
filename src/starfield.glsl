// ===================================================================================
// Ciel étoilé d'Outer Wilds — reproduction de Starfield_mat + DistantSupernovaNebula.
// GLSL 330. Données : proxies/extra/stars/ (stars_gpu.py construit les textures).
// Renvoie une couleur LINÉAIRE HDR (comme le jeu avant bloom/tonemapping).
// Voir specs/starfield.md pour l'origine de chaque nombre.
// ===================================================================================
uniform sampler2D starTex;    // RGBA32F, 3 lignes x N : (px,py,demiCôtéPx,brightness) / (rgb linéaire,0) / (deathStart,deathLength,supernova,dist)
uniform sampler2D cellTex;    // RG32F, grille de cases skyCell px : (premier indice, nombre)
uniform sampler2D snTex;      // RGBA32F, 2 lignes x nSN : (px,py,deathEnd,dist) / (rgb GAMMA de l'étoile, graine)
uniform sampler2D starSprite; // star_sprite.png (Effects_SPA_Star_d, sRGB, mipmaps)
uniform sampler2D nebSprite;  // Effects_Eye_StarSplatter_d (4x4 vignettes) : alpha + mipmaps du jeu (nebula_splatter_mips.npz)
uniform float skyCell;        // 32
uniform sampler2D snCellTex;  // RG32F, grille de cases snCell px : (premier indice dans snIdxTex, nombre)
uniform sampler2D snIdxTex;   // R32F, 4096 de large : indices de supernovas
uniform float snCell;         // 256
uniform vec2 skyOrigin;       // coin bas-gauche de la grille (px du panorama, le ciel entier déborde)
uniform int nSN;              // nombre de supernovas visibles
uniform float sizeK;          // px par radian pour les tailles (≈1028 à 1440p = taille en pixels du jeu)

// --- Starfield_mat ---
const float SF_BRIGHTNESS = 0.5;                    // _Brightness (Saturation = 1 -> sans effet)
// --- DistantSupernovaNebula (ParticleSystem + matériau "Skybox Supernova") ---
const float NEB_SIM_SPEED = 0.3;                    // simulationSpeed : 1 s réelle = 0,3 s de simulation
const float NEB_SCALE     = 0.6;                    // échelle du prefab (scalingMode Local)
const vec3  NEB_START     = vec3(0.7647, 0.8540, 1.0);   // startColor, multipliée par la couleur de l'étoile
const vec3  NEB_END       = vec3(0.1569, 0.2980, 0.5608); // couleur de fin du dégradé "color over lifetime"
// _Color du matériau = (4.994, 6.602, 7.507) [HDR]. Projet Unity en espace LINÉAIRE : les couleurs de matériau
// sont converties gamma -> linéaire avant d'arriver au shader (drapeau HDR, pas [Gamma]) ; au-delà de 1,
// Unity applique pow(x, 2.2) (GammaToLinearSpaceExact). D'où ~×7 à ×11 par rapport à la valeur brute :
// c'est ce qui rend les mouchetures érodées éclatantes (et fait baver le bloom).
// nico (28/10) : dans le jeu il n'y a « pas de halo ou presque » -> la conversion pow 2,2 était de trop.
const vec3  NEB_COLOR     = vec3(4.994, 6.602, 7.507);
const float NEB_CUTOFF    = 0.01;                   // _Cutoff
// Texture Effects_Eye_StarSplatter_d : filtre « Bilinear » (pas de mélange entre niveaux de mip) -> niveau arrondi.
// Plus de halo artificiel (ancien nebHaze) : le bloom de post.glsl fait la lueur, comme le jeu.

uint owHash(uint x) { x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16; return x; }
float owRnd(uint key, uint k) { return float(owHash(key * 16u + k) >> 8) * (1.0 / 16777216.0); }

// --- Étoiles fixes (8685 dans le jeu, ~700 dans la fenêtre) ---
vec3 owStars(vec2 gp, float T) {
  vec3 c = vec3(0.0);
  ivec2 gsz = textureSize(cellTex, 0);
  ivec2 cc = ivec2(floor((gp - skyOrigin) / skyCell));
  for (int dy = -1; dy <= 1; dy++)
  for (int dx = -1; dx <= 1; dx++) {
    ivec2 q = cc + ivec2(dx, dy);
    if (q.x < 0 || q.y < 0 || q.x >= gsz.x || q.y >= gsz.y) continue;
    vec2 se = texelFetch(cellTex, q, 0).xy;
    int s0 = int(se.x), n = int(se.y);
    for (int i = 0; i < n; i++) {
      vec4 a = texelFetch(starTex, ivec2(s0 + i, 0), 0);
      vec2 d = gp - a.xy;
      float hs0 = max(a.z, 1.0);
      if (max(abs(d.x), abs(d.y)) > hs0) continue;
      vec4 t = texelFetch(starTex, ivec2(s0 + i, 2), 0);
      float k = clamp((T - t.x) / t.y, 0.0, 1.0);      // mort : 0 -> 1 sur deathLength
      if (k >= 1.0) continue;                           // o3.x = -1 -> discard
      bool sn = t.z > 0.5;
      float sz = sn ? 1.0 - k : 1.0;                    // supernova : rétrécit…
      float br = sn ? 1.0 + 3.0 * k : 1.0 - k;          // …en brillant jusqu'à x4 ; sinon simple fondu
      float hs = a.z * sz;
      // quad de moins d'un pixel : on garde 1 px et on conserve l'énergie (anti-scintillement)
      float hq = max(hs, 1.0), e = (hs * hs) / (hq * hq);
      if (max(abs(d.x), abs(d.y)) > hq) continue;
      vec2 uv = d / (2.0 * hq) + 0.5;
      vec3 tx = textureLod(starSprite, uv, max(log2(128.0 / (2.0 * hq)), 0.0)).rgb;
      c += tx * texelFetch(starTex, ivec2(s0 + i, 1), 0).rgb * (a.w * br * SF_BRIGHTNESS * e);
    }
  }
  return c;
}

// --- Nébuleuses des supernovas lointaines ---
float nebSizeCurve(float x) {   // Size over lifetime : clés (0,0,pente 0.393) (1,1,pente 2.043), Hermite
  float x2 = x * x, x3 = x2 * x;
  return (x3 - 2.0 * x2 + x) * 0.392983 + (-2.0 * x3 + 3.0 * x2) + (x3 - x2) * 2.042551;
}

vec3 owNebulae(vec2 gp, float T) {
  vec3 c = vec3(0.0);
  const int   CYC[3] = int[3](15, 9, 8);
  const float ITV[3] = float[3](0.07, 0.11, 0.13);
  const int   CMIN[3] = int[3](1, 2, 3);
  const int   CMAX[3] = int[3](2, 3, 7);
  ivec2 sq = ivec2(floor((gp - skyOrigin) / snCell));
  ivec2 ssz = textureSize(snCellTex, 0);
  if (sq.x < 0 || sq.y < 0 || sq.x >= ssz.x || sq.y >= ssz.y) return c;
  vec2 se = texelFetch(snCellTex, sq, 0).xy;
  int j0 = int(se.x), nj = int(se.y);
  for (int jj = 0; jj < nj; jj++) {
    int jx = j0 + jj;
    int s = int(texelFetch(snIdxTex, ivec2(jx % 4096, jx / 4096), 0).r);
    vec4 a = texelFetch(snTex, ivec2(s, 0), 0);        // px, py, deathEnd, dist
    float tr = T - a.z;
    if (tr < 0.0) break;                                 // triées par deathEnd
    float sim = tr * NEB_SIM_SPEED;
    if (sim > 12.1) continue;                            // 1,04 s d'émission + 11 s de vie max
    float ppu = sizeK / a.w;                             // px par unité monde à cette distance
    vec2 d0 = gp - a.xy;
    if (dot(d0, d0) > (3.1 * ppu) * (3.1 * ppu)) continue;
    vec4 b = texelFetch(snTex, ivec2(s, 1), 0);
    vec3 base = NEB_START * b.rgb;
    uint seed = uint(b.a);
    for (int bu = 0; bu < 3; bu++)
    for (int k = 0; k < 15; k++) {
      if (k >= CYC[bu]) break;
      float te = float(k) * ITV[bu];                    // instant d'émission (temps de simulation)
      float age = sim - te;
      if (age <= 0.0) break;
      uint key0 = seed * 4096u + uint(bu) * 1024u + uint(k) * 16u;
      int cnt = CMIN[bu] + min(int(owRnd(key0, 15u) * float(CMAX[bu] - CMIN[bu] + 1)), CMAX[bu] - CMIN[bu]);
      for (int j = 0; j < 7; j++) {
        if (j >= cnt) break;
        uint key = key0 + uint(j);
        float life = mix(7.0, 11.0, owRnd(key, 0u));
        if (age >= life) continue;
        float x = age / life;
        float size = mix(0.5, 0.7, owRnd(key, 1u)) * 10.0 * nebSizeCurve(x) * NEB_SCALE;  // largeur (unités)
        float hp = 0.5 * size * ppu;                     // demi-côté (px)
        // dérive : vitesse 0.015*(te/10-1) dans une direction aléatoire (sphère), quasi nulle
        float z = owRnd(key, 2u) * 2.0 - 1.0, ph = owRnd(key, 3u) * 6.2831853;
        vec2 dir = sqrt(1.0 - z * z) * vec2(cos(ph), sin(ph));
        vec2 d = d0 - dir * (0.015 * (te / 10.0 - 1.0) * age * NEB_SCALE * ppu);
        if (dot(d, d) > 2.0 * hp * hp) continue;
        float rot = owRnd(key, 4u) * 6.2831853 + mix(-0.0872665, 0.0872665, owRnd(key, 5u)) * age;
        float cr = cos(rot), sr = sin(rot);
        vec2 uv = vec2(cr * d.x + sr * d.y, -sr * d.x + cr * d.y) / (2.0 * hp) + 0.5;
        if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) continue;
        float al = x < 0.05 ? x / 0.05 * 0.7843 : 0.7843 * (1.0 - x) / 0.95;   // alpha (0:0)(0.05:0.784)(1:0)
        float thr = NEB_CUTOFF * al + 1.0 - al;
        vec3 vc = base * mix(vec3(1.0), NEB_END, x) * NEB_COLOR;                // rgb blanc -> NEB_END
        float fr = floor(owRnd(key, 6u) * 15.0);        // startFrame aléatoire 0..0,9375 -> vignettes 0..14
        // vignette 0 = en haut à gauche ; texture en ordre Unity (v = 0 en bas)
        vec2 tuv = (vec2(mod(fr, 4.0), 3.0 - floor(fr / 4.0)) + uv) * 0.25;
        // niveau de mip continu (pas de saut de motif quand la particule grossit) et 4 échantillons
        // par pixel : les mouchetures ne fourmillent pas en tournant (nico : « ça ne scintille pas »)
        float lod = clamp(log2(256.0 / (2.0 * hp)), 0.0, 8.0);
        vec2 o = vec2(0.25 / (2.0 * hp)) * 0.25;         // quart de pixel, en UV de vignette (×0,25 atlas)
        float e = 0.0;
        for (int q = 0; q < 4; q++) {
          vec2 off = vec2((q & 1) == 0 ? -o.x : o.x, (q & 2) == 0 ? -o.y : o.y);
          float ta = textureLod(nebSprite, tuv + off, lod).a;
          e += clamp(ta - thr, 0.0, 1.0);                 // shader "Skybox Supernova" : érosion par l'alpha
        }
        c += 0.25 * e * vc;
      }
    }
  }
  return c;
}

vec3 owSky(vec2 gp, float T) { return owStars(gp, T) + owNebulae(gp, T); }
