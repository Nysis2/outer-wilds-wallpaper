#version 330
// Passe de composition : Soleil, sable des Jumelles, ciel, lueurs et
// supernova, par-dessus les modèles du jeu (couleur + profondeur).
uniform sampler2D meshCol;
uniform sampler2D meshT;
uniform float T, Tm, RS, LI, WALL, TSN, GROW, RED, WHITE;
uniform vec3 LC;
uniform vec2 res;
uniform float panelX, totalW, halfW, elev, camBack;
uniform vec3 camR, camU, camD, camO;   // repère de la caméra ; camO = centre du plan de départ des rayons
uniform float camS, camTan, pxSun;     // demi-largeur de ce plan (m), tan du demi-champ (0 = orthographique), px/m au Soleil
uniform float skyK;                    // px par radian du ciel (stars_gpu)
uniform int skyFree;                   // 0 = vue d'ensemble (ciel tel quel), 1 = caméra tournée
uniform float skyW;                    // 0 = ciel lu « en fenêtre » (vue d'ensemble), 1 = vraie perspective du zoom
uniform float rAsh, rEmb, sandOn, comR, comAlive, stAlive, lava;
uniform vec3 comVel;
uniform vec3 p_sunstation, p_ash, p_ember, p_th, p_attlerock, p_bh, p_lantern, p_gd, p_opc, p_db, p_comet, p_qm, p_wh, p_whs;
// Soleil (valeurs du jeu, calculées dans sun.py)
uniform sampler2D rampA, rampB, rampSN, hMain, hSpot, shockTex, shockLayerTex, addTex;
uniform int rampSel;
uniform vec3 sunCol, skyCol;
uniform float colorTime, snR, snA, shR, shA, snTs, qmVis;
uniform vec4 scMain, mvMain, scMacro, mvMacro, scSpot, mvSpot;
out vec4 fragColor;

#define TOTAL_W totalW
const float PI = 3.14159265, TAU = 6.28318531;
// Grossissements (identiques à sim.py)
const float S_TW = 1.0, S_TH = 1.0, S_BH = 1.0, S_GD = 1.0, S_DB = 1.0, S_IL = 1.0, S_QM = 1.0;   // vraie échelle

vec3 CR, CU, CD, ro, rd;
vec3 pSun = vec3(0.0);
#define pAsh p_ash
#define pEmb p_ember
#define pTH p_th
#define pAR p_attlerock
#define pBH p_bh
#define pHL p_lantern
#define pGD p_gd
#define pOPC p_opc
#define pDB p_db
#define pIL p_comet
#define vIL comVel
#define ilR comR
#define ilAlive comAlive
#define pWH p_wh
#define pWHS p_whs
#define pQM p_qm
#define pSt p_sunstation
const float R_EMB = 170.0 * S_TW, R_TH = 250.0 * S_TH, R_AR = 80.0 * S_TH, R_BH = 290.0 * S_BH,
            R_GD = 900.0 * S_GD, R_DB = 630.0 * S_DB, R_IL = 83.0 * S_IL, R_WH = 120.0, R_QM = 100.0 * S_QM;
float rHL;

// ---------- Bruits ----------
float h11(float p) { p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
float h21(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float h31(vec3 p) { p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
vec3 h33(vec3 p) {
  p = fract(p * vec3(0.1031, 0.1030, 0.0973));
  p += dot(p, p.yxz + 33.33);
  return fract((p.xxy + p.yxx) * p.zyx);
}
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(h31(i), h31(i + vec3(1, 0, 0)), f.x),
                 mix(h31(i + vec3(0, 1, 0)), h31(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(h31(i + vec3(0, 0, 1)), h31(i + vec3(1, 0, 1)), f.x),
                 mix(h31(i + vec3(0, 1, 1)), h31(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float fbm(vec3 p, int o) {
  float a = 0.5, s = 0.0;
  for (int i = 0; i < 6; i++) {
    if (i >= o) break;
    s += a * noise(p);
    p = p * 2.03 + vec3(1.7, 9.2, 3.1);
    a *= 0.5;
  }
  return s;
}
// Voronoi 3D : (distance au 1er point, au 2e, identifiant de la cellule)
vec3 voro(vec3 p) {
  vec3 i = floor(p), f = fract(p);
  float d1 = 8.0, d2 = 8.0, id = 0.0;
  for (int z = -1; z <= 1; z++)
  for (int y = -1; y <= 1; y++)
  for (int x = -1; x <= 1; x++) {
    vec3 g = vec3(x, y, z);
    vec3 r = g + h33(i + g) - f;
    float d = dot(r, r);
    if (d < d1) { d2 = d1; d1 = d; id = h31(i + g + 17.3); }
    else if (d < d2) d2 = d;
  }
  return vec3(sqrt(d1), sqrt(d2), id);
}

// ---------- Outils ----------
vec3 hex(int c) { return pow(vec3(float((c >> 16) & 255), float((c >> 8) & 255), float(c & 255)) / 255.0, vec3(2.2)); }   // en linéaire
vec3 rotY(vec3 v, float a) { float c = cos(a), s = sin(a); return vec3(c * v.x + s * v.z, v.y, -s * v.x + c * v.z); }
vec3 rotX(vec3 v, float a) { float c = cos(a), s = sin(a); return vec3(v.x, c * v.y - s * v.z, s * v.y + c * v.z); }
// Repère local d'un astre qui tourne sur lui-même (axe un peu incliné)
vec3 toLocal(vec3 n, float period, float tilt) {
  return rotY(rotX(n, -tilt), -TAU * Tm / period);
}
vec3 orbit(float a, float per, float a0, float dir, float t) {
  float th = radians(a0) + dir * TAU * t / per;
  return a * vec3(cos(th), 0.0, sin(th));
}
vec2 sph(vec3 c, float r) {          // intersection rayon / sphère
  vec3 oc = ro - c;
  float b = dot(oc, rd), q = dot(oc, oc) - r * r, h = b * b - q;
  if (h < 0.0) return vec2(-1.0);
  h = sqrt(h);
  return vec2(-b - h, -b + h);
}
float rhoOf(vec3 c, out float tc) {   // distance entre le rayon et un point
  vec3 v = c - ro; tc = dot(v, rd);
  return length(v - rd * tc);
}
vec2 scr(vec3 p) { return vec2(dot(p, CR), dot(p, CU)); }   // position à l'écran (m)

vec3 lightAt(vec3 p, vec3 n, float wrap) {
  vec3 L = normalize(pSun - p);
  float d = max(0.0, (dot(n, L) + wrap) / (1.0 + wrap));
  return LC * LI * d * 1.2 + vec3(0.025, 0.028, 0.035);
}


// ---------- Surface du Soleil (shader « Sun/Surface » du jeu) ----------
float gSunPx;   // rayon du Soleil en pixels (pour choisir le niveau de détail des textures)
vec4 sunUV(vec3 n) { return vec4(atan(n.x, n.z), asin(clamp(n.y, -1.0, 1.0)), n.x, n.z) * (1.0 / PI) + 0.5; }
vec4 flowW(float u, float t, vec4 sc, vec4 mv) {     // fondu cyclique entre les 4 canaux
  vec4 ph = t * sc.z + vec4(0.0, 1.0, 2.0, 3.0) + sin(6.28 * u * mv.z);
  vec4 w = 1.0 - min(abs(fract(ph * 0.25) * 4.0 - 2.0), 1.0);
  return mix(w, w * w * (3.0 - 2.0 * w), mv.w);
}
float layerH(sampler2D H, vec2 uv, float uw, float t, vec4 sc, vec4 mv, float px) {
  float lod = log2(max(float(textureSize(H, 0).x) / (PI * px * sc.x), 1.0));
  return (dot(textureLod(H, uv / sc.x + mv.xy * t, lod), flowW(uw, t, sc, mv)) - 0.5) * sc.y;
}
float sunHeight(vec3 n, float t, vec4 sM, vec4 mM, vec4 sA, vec4 mA, vec4 sS, vec4 mS, float spot, float px) {
  vec4 uv = sunUV(n);
  float he = layerH(hMain, uv.xy, uv.x, t, sA, mA, px) + layerH(hMain, uv.xy, uv.x, t, sM, mM, px);
  float hp = layerH(hMain, uv.zw, uv.z, t, sA, mA, px) + layerH(hMain, uv.zw, uv.z, t, sM, mM, px);
  if (spot > 0.5) { he += layerH(hSpot, uv.xy, uv.x, t, sS, mS, px); hp += layerH(hSpot, uv.zw, uv.z, t, sS, mS, px); }
  return mix(he, hp, abs(n.y));
}
float sunH(vec3 n) { return sunHeight(n, T, scMain, mvMain, scMacro, mvMacro, scSpot, mvSpot, 1.0, gSunPx); }
vec3 shadeSun(vec3 p) {
  vec3 n = normalize(p - pSun);
  float v = sunH(n) / max(scMain.y, scMacro.y) + 0.5;
  vec2 r = vec2(colorTime, clamp(v, 0.0, 1.0));
  vec3 c = rampSel == 0 ? texture(rampA, r).rgb : texture(rampB, r).rgb;
  return c * sunCol;                     // émissif, linéaire HDR
}
// Supernova : même shader, matériau Terrain_SUN_Supernova_mat (sans taches)
const vec4 SN_SM = vec4(0.2, 0.05, 0.5, 2.0), SN_MM = vec4(0.01, 0.01, 10.0, 0.0);
const vec4 SN_SA = vec4(1.0, 0.2, 0.3, 1.0), SN_MA = vec4(-0.02, -0.02, 1.0, 1.0);
float snH(vec3 n, float px) { return sunHeight(n, T, SN_SM, SN_MM, SN_SA, SN_MA, vec4(1.0), vec4(0.0), 0.0, px); }
vec3 snRamp(float h) { return texture(rampSN, vec2(0.5, clamp(h / 0.2 + 0.5, 0.0, 1.0))).rgb; }

vec3 shadeSand(vec3 p, vec3 c, float ember) {
  vec3 n = normalize(p - c);
  float rip = sin(n.y * 60.0 + fbm(n * 5.0, 3) * 10.0) * 0.5 + 0.5;
  vec3 col = mix(hex(0x806747), hex(0xBD9965), 0.75 + 0.25 * rip);
  col = mix(col, hex(0xCFA56E), ember * 0.4);
  return col * lightAt(p, n, 0.15) * 1.15;
}
vec3 glowPoint(vec3 c, float size, vec3 col, float bt) {
  float tc; float rho = rhoOf(c, tc);
  if (tc > bt) return vec3(0.0);
  return col * exp(-rho * rho / (size * size));
}

vec3 atmo(vec3 c, float R, float H, vec3 col, float bt) {
  float tc; float rho = rhoOf(c, tc);
  if (rho > R + H || bt < tc - R - H * 0.5) return vec3(0.0);
  vec3 q = ro + rd * tc - c;
  vec3 n = length(q) > 0.0 ? normalize(q) : vec3(0.0, 1.0, 0.0);
  float l = smoothstep(-0.35, 0.6, dot(n, normalize(pSun - c)));
  float a = rho > R ? pow(1.0 - (rho - R) / H, 2.2) : pow(rho / R, 10.0);
  return col * a * l * min(LI, 1.0) * 0.75;
}

// Couche de choc (« Shock Layer Shell ») : arc bleu face au Soleil qui apparaît
// quand le mur de la supernova approche (D = distance de référence du jeu)
vec3 shockLayer(vec3 c, float Rp, float D, float len, float bt) {
  if (snR <= 0.0) return vec3(0.0);
  float TF = 1.0 - clamp((snR - 0.1 * D) / (0.9 * D), 0.0, 1.0);
  if (TF >= 1.0) return vec3(0.0);
  float Rs = Rp * 1.3;
  vec3 Dir = normalize(c);
  float tc; float rho = rhoOf(c, tc);
  if (rho > Rs + len) return vec3(0.0);
  vec3 sum = vec3(0.0);
  // coque étirée vers l'aval : ellipsoïde (axe Dir : Rs+len) côté aval, sphère côté Soleil
  for (int side = 0; side < 2; side++) {
    float ax = side == 0 ? Rs : Rs + len;
    vec3 oc = ro - c;
    // espace où l'ellipsoïde devient une sphère de rayon Rs
    float k = Rs / ax;
    vec3 o2 = oc + Dir * dot(oc, Dir) * (k - 1.0), d2 = rd + Dir * dot(rd, Dir) * (k - 1.0);
    float A = dot(d2, d2), B = dot(o2, d2), C = dot(o2, o2) - Rs * Rs, h = B * B - A * C;
    if (h < 0.0) continue;
    h = sqrt(h);
    for (int f = 0; f < 2; f++) {
      float t = (-B + (f == 0 ? -h : h)) / A;
      vec3 q = oc + rd * t;
      float along = dot(q, Dir);
      if ((side == 0) != (along < 0.0)) continue;
      if (t < 0.0 || t > bt) continue;
      vec3 n = normalize(o2 + d2 * t);
      float d = dot(n, Dir);
      float g = (0.375 - 0.5 * d) / 0.875;
      float I = pow(clamp(g - TF, 0.0, 1.0) / max(1.0 - TF, 0.001), 2.0) * pow(clamp((1.0 - g - 0.022) / 0.16, 0.0, 1.0), 2.0);
      vec3 ax2 = normalize(cross(Dir, vec3(0.0, 1.0, 0.0)));
      float az = atan(dot(n, cross(Dir, ax2)), dot(n, ax2));
      float tx = texture(shockLayerTex, vec2(az / TAU * 5.0, g * 0.5 - T * 0.05)).r;
      sum += vec3(0.357, 0.784, 1.0) * tx * I;
    }
  }
  return sum;
}

vec3 stars(vec2 gp) {
  vec3 c = vec3(0.0);
  for (int l = 0; l < 3; l++) {
    float cs = l == 0 ? 3.0 : (l == 1 ? 8.0 : 22.0);
    float dens = l == 0 ? 0.025 : (l == 1 ? 0.06 : 0.08);
    vec2 g = gp / cs, id = floor(g), f = g - id;
    id += float(l) * 117.0;
    float h = h21(id);
    if (h >= dens) continue;
    vec2 o = vec2(h21(id + 3.1), h21(id + 7.7)) * 0.8 + 0.1;
    float d = length((f - o) * cs);
    float b = pow(h21(id + 11.3), 3.0) * (l == 0 ? 0.25 : (l == 1 ? 0.7 : 1.5)) + 0.03;
    float sz = l == 2 ? 1.25 : 0.75;
    float ph = h21(id + 5.5);
    vec3 sc = ph < 0.6 ? vec3(1.0) : (ph < 0.78 ? hex(0xA9D2FF) : (ph < 0.92 ? hex(0xFFE49A) : hex(0xF3AE69)));
    // Une partie des étoiles meurt pendant la boucle
    float td = 1320.0 * sqrt(h21(id + 31.7));
    float alive = h21(id + 23.9) < 0.35 ? 1.0 - smoothstep(td, td + 4.0, T) : 1.0;
    float tw = 0.85 + 0.15 * sin(T * (0.7 + h * 9.0) + h * 40.0);
    c += sc * b * alive * tw * exp(-d * d / (sz * sz));
  }
  // Supernovas lointaines, de plus en plus fréquentes
  for (int i = 0; i < 40; i++) {
    float fi = float(i);
    float tn = 1320.0 * pow(h11(fi * 1.7 + 0.3), 0.333);
    float dt = T - tn;
    if (dt < 0.0 || dt > 7.0) continue;
    vec2 np = vec2(h11(fi * 3.3 + 0.1) * TOTAL_W, h11(fi * 5.9 + 0.7) * res.y);
    float d = length(gp - np);
    float env = smoothstep(0.0, 0.5, dt) * exp(-dt * 0.7);
    float size = 2.0 + dt * 3.0;
    float ph = h11(fi * 9.1);
    vec3 sc = ph < 0.5 ? hex(0xCFE6FF) : (ph < 0.8 ? hex(0xFFE49A) : hex(0xFFB27A));
    c += sc * env * (exp(-d * d / (size * size)) * 2.0 + exp(-d / (size * 5.0)) * 0.15);
  }
  return c;
}

// Ciel : la caméra tournée lit le ciel entier rangé dans la projection de la vue d'ensemble
// (azimut et hauteur linéaires en pixels autour de la visée d'origine, stars_gpu.py).
// Direction de chaque pixel : au début d'un zoom, celle de la vue d'ensemble (200° sur le
// panorama, skyK px/rad) pour ne pas sauter ; une fois zoomé (skyW = 1), le vrai rayon de la
// caméra perspective (rd), sinon les étoiles défilaient à une autre vitesse que les astres
// quand on tournait autour (le zoom a un champ de 100°, pas 200°).
vec2 skyPx(vec2 gp) {
  if (skyFree == 0) return gp;
  vec2 c = vec2(TOTAL_W, res.y) * 0.5;
  vec2 a = (gp - c) / skyK;                       // azimut, hauteur dans le repère de la caméra
  vec3 d = cos(a.y) * (sin(a.x) * CR + cos(a.x) * CD) + sin(a.y) * CU;
  d = normalize(mix(d, rd, skyW));
  vec3 D0 = vec3(0.0, -sin(elev), cos(elev)), U0 = vec3(0.0, cos(elev), sin(elev));
  return c + vec2(atan(d.x, dot(d, D0)), asin(clamp(dot(d, U0), -1.0, 1.0))) * skyK;
}

// Trou noir de Cravité : shader « Outer Wilds/Effects/Singularity » du jeu (globalgamemanagers
// pid 15, Effects_BH_BlackHole_mat : _Radius 40, _MassScale 1, _MaxDistortRadius 95,
// _DistortFadeDist 55, _Color noir ; sphère inversée de 100 m, testée contre la profondeur).
// Le jeu relit l'image déjà rendue (_FinalGrabTex) à une position déviée vers le centre :
//   Q = point du segment caméra -> scène le plus proche du centre, d = |C - Q|
//   P' = P + dir(C - Q) x (R / d)² x masse x sat((95 - d) / 55) x |P - caméra|
// et noir si d < 40. Ici : on dévie le pixel AVANT toute la composition (modèles, ciel,
// Soleil…), ce qui revient au même ; le bord de l'image est replié en miroir comme le jeu.
const float BH_R = 40.0, BH_MASS = 1.0, BH_MAXD = 95.0, BH_FADE = 55.0, BH_SPHERE = 100.0;
bool bhBlack = false;

vec2 camPixel(vec3 X) {          // point du monde -> pixel du panorama (inverse de main)
  vec2 off;
  if (camTan > 0.0) {
    vec3 E = camO - camD * camS / camTan;
    vec3 v = X - E;
    off = vec2(dot(v, camR), dot(v, camU)) / (max(dot(v, camD), 1e-3) * camTan);
  } else {
    off = vec2(dot(X - camO, camR), dot(X - camO, camU)) / camS;
  }
  return off * (TOTAL_W * 0.5) + vec2(TOTAL_W, res.y) * 0.5 - vec2(panelX, 0.0);
}

vec2 blackHoleLens(vec2 fc) {
  vec2 gp = vec2(fc.x + panelX, fc.y);
  vec2 nq = (gp - vec2(TOTAL_W, res.y) * 0.5) / (TOTAL_W * 0.5);
  vec3 off = camR * nq.x + camU * nq.y;
  vec3 o = camO + camS * off;
  vec3 d = normalize(camD + camTan * off);
  vec3 C = p_bh;
  float tc = dot(C - o, d);
  float r2 = dot(C - o, C - o) - tc * tc;
  if (r2 > BH_SPHERE * BH_SPHERE) return fc;              // le rayon ne traverse pas la sphère
  float tOut = tc + sqrt(BH_SPHERE * BH_SPHERE - r2);     // face arrière (sphère inversée)
  if (tOut <= 0.0) return fc;
  float zr = dot(d, camD);
  vec4 mc = texelFetch(meshCol, ivec2(fc), 0);
  float tScene = mc.a > 0.5 ? texelFetch(meshT, ivec2(fc), 0).r / zr : 1e7;
  if (tScene < tOut) return fc;                           // caché par la croûte
  vec3 P = o + d * tScene;
  float t = clamp(dot(C - o, P - o) / dot(P - o, P - o), 0.0, 1.0);
  vec3 D = C - (o + (P - o) * t);
  float dist = length(D);
  if (dist < BH_R) { bhBlack = true; return fc; }
  float fade = clamp((BH_MAXD - dist) / BH_FADE, 0.0, 1.0);
  vec3 P2 = P + D / dist * (BH_R * BH_R / (dist * dist)) * BH_MASS * fade * length(P - o);
  return camPixel(P2);
}

void main() {
  vec2 fragCoord = blackHoleLens(gl_FragCoord.xy);
  if (bhBlack) { fragColor = vec4(0.0, 0.0, 0.0, 1.0); return; }
  // miroir au bord du panneau pour les textures de la passe 3D (comme le jeu au bord de l'écran)
  vec2 fcTex = res - abs(res - abs(fragCoord));
  fcTex = clamp(fcTex, vec2(0.0), res - 1.0);
  rHL = lava * S_BH;

  // Caméra : orthographique (vue d'ensemble) ou perspective (zoom sur un astre, camera.py)
  vec2 gp = vec2(fragCoord.x + panelX, fragCoord.y);
  vec2 nq = (gp - vec2(TOTAL_W, res.y) * 0.5) / (TOTAL_W * 0.5);
  CR = camR; CU = camU; CD = camD;
  vec3 off = CR * nq.x + CU * nq.y;
  ro = camO + camS * off;
  rd = normalize(CD + camTan * off);
  float zr = dot(rd, CD);                       // profondeur par mètre de rayon (1 en orthographique)
  float scale = TOTAL_W * 0.5 * pxSun;          // px par mètre au niveau du Soleil
  gSunPx = RS * scale;

  // ---------- Modèles du jeu (passe 3D) ----------
  float bt = 1e9; vec3 bc = vec3(0.0); vec2 h;
  vec4 mc = texelFetch(meshCol, ivec2(fcTex), 0);
  vec3 meshGlow = vec3(0.0);     // coquilles (atmosphères, queues…) hors des silhouettes
  if (mc.a > 0.5) { bt = texelFetch(meshT, ivec2(fcTex), 0).r / zr; bc = mc.rgb; } else meshGlow = mc.rgb;
  bool sunAlive = T < 1330.0;
  float tcS; float rhoS = rhoOf(pSun, tcS);
  float Rsil = RS;              // rayon du bord à ce pixel (bosselé pendant l'effondrement)
  if (sunAlive) {
    // Pendant l'effondrement la surface se déforme (jusqu'à ±40 % du rayon) : bord bosselé
    float amp = max(scMain.y, scMacro.y);
    vec3 nRim = normalize(ro + rd * tcS - pSun);
    if (amp > 0.08 && rhoS < RS * 1.6) Rsil = RS * (1.0 + sunH(nRim));
    if (rhoS < Rsil && tcS > 0.0) {                 // (tcS < 0 : Soleil derrière la caméra)
      float tS = rhoS < RS ? tcS - sqrt(RS * RS - rhoS * rhoS) : tcS;
      if (tS < bt) { bt = tS; bc = shadeSun(rhoS < RS ? ro + rd * tS : pSun + nRim * RS); }
    }
  }
  // Sphères de sable des Jumelles (le sable passe d'Ash Twin à Ember Twin)
  h = sph(pAsh, rAsh);  if (h.x > 0.0 && h.x < bt) { bt = h.x; bc = shadeSand(ro + rd * h.x, pAsh, 0.0); }
  h = sph(pEmb, rEmb);  if (h.x > 0.0 && h.x < bt) { bt = h.x; bc = shadeSand(ro + rd * h.x, pEmb, 1.0); }
  // Colonne de sable entre les Jumelles (2:00 → 20:20)
  {
    float on = sandOn;           // sim.py (SandFunnelController du jeu)
    if (on > 0.0) {
      vec3 u = normalize(pEmb - pAsh);
      vec3 A = pAsh + u * rAsh * 0.95, B = pEmb - u * rEmb * 0.95;
      // point du segment le plus proche du rayon (en orthographique : projection à l'écran)
      vec3 ba = B - A, w0 = A - ro;
      float qa = dot(ba, ba), qb = dot(ba, rd), qd = dot(ba, w0), qe = dot(rd, w0);
      float den = qa - qb * qb;
      float hh = clamp(den > 1e-6 ? (qb * qe - qd) / den : 0.0, 0.0, 1.0);
      float w = 32.0 * S_TW * on * (1.0 - 0.3 * sin(PI * hh));
      vec3 pc = mix(A, B, hh);
      vec3 dv = ro + rd * dot(pc - ro, rd) - pc;
      float d = length(dv);
      if (d < w) {
        float tcol = dot(pc - ro, rd) - sqrt(1.0 - (d / w) * (d / w)) * w;
        if (tcol > 0.0 && tcol < bt) {
          float side = d / w * sign(dot(cross(dv, ba), rd));
          float flow = noise(vec3(hh * 18.0 - T * 1.2, side * 3.0 + hh * 6.0, 0.0));
          vec3 c = hex(0xD8B27A) * (0.75 + 0.4 * flow) * (0.55 + 0.45 * sqrt(1.0 - side * side));
          bt = tcol; bc = c * (LC * LI * 0.9 + 0.12);
        }
      }
    }
  }

  // ciel plafonné sous le seuil du bloom : explosions d étoiles nettes, sans halo (nico, 28/10)
  vec3 col = (bt < 1e8 ? bc : min(owSky(skyPx(gp), T), vec3(1.05))) + meshGlow;

  // ---------- Bord de l'atmosphère du Soleil (le grand halo vient du bloom) ----------
  // la lueur part du vrai bord (Rsil) : sinon les creux du relief restaient noirs
  if (sunAlive && rhoS > Rsil && rhoS < 1.5 * RS && bt > tcS && tcS > 0.0)
    col += 0.8 * skyCol * exp(-17.5 * max(rhoS / Rsil - 1.0, 0.0));
  // Éruptions solaires (passe additive des vrais maillages)
  col += texelFetch(addTex, ivec2(fcTex), 0).rgb;

  // (atmosphères : vraies coquilles du jeu, passe shell de render.py)

  // (trou blanc : le jeu ne montre de loin qu'une sphère blanche « Unlit/Color », passe 3D)

  // (queues de l'Intrus : maillages « Flame » du jeu, passe shell)

  // Couches de choc (distances de référence du jeu : SupernovaPlanetEffectController)
  if (snR > 0.0) {
    col += shockLayer(pTH, R_TH, 8593.0, 300.0, bt) + shockLayer(pAR, R_AR, 8593.0, 300.0, bt)
         + shockLayer(pBH, R_BH, 11691.0, 300.0, bt) + shockLayer(pHL, rHL, 11691.0, 300.0, bt)
         + shockLayer(pGD, R_GD, 16448.0, 600.0, bt) + shockLayer(pOPC, 100.0, 16448.0, 600.0, bt)
         + shockLayer(pAsh, R_EMB, 3536.0, 300.0, bt) + shockLayer(pEmb, R_EMB, 3536.0, 300.0, bt)
         + shockLayer(pDB, R_DB, 20000.0, 300.0, bt) + shockLayer(pWHS, 60.0, 23000.0, 300.0, bt);
    if (qmVis > 0.5) col += shockLayer(pQM, R_QM, 5000.0, 300.0, bt);
    if (ilAlive > 0.5) col += shockLayer(pIL, R_IL, 20000.0, 300.0, bt);
  }

  // ---------- Supernova (shader « Effects/Supernova » : additif, les deux faces) ----------
  if (snR > 0.0 && snA > 0.0) {
    float px = snR * scale;
    vec3 nRim = normalize(ro + rd * tcS - pSun);
    float Reff = snR * (1.0 + snH(nRim, px));          // bord bosselé
    if (rhoS < Reff) {
      float x = rhoS / Reff, z = sqrt(Reff * Reff - rhoS * rhoS);
      vec3 q = ro + rd * tcS - pSun;
      vec3 nF = normalize(q - rd * z), nB = normalize(q + rd * z);
      vec3 c = vec3(0.0);
      if (tcS - z > 0.0 && tcS - z < bt) c += snRamp(snH(nF, px));
      if (tcS + z > 0.0 && tcS + z < bt) c += snRamp(snH(nB, px));
      col += c * 11.2116 * snA * (1.0 - x * x) * (1.0 - x * x);
    }
  }
  // Onde de choc (« Supernova Shockwave » : anneau de points bleus, bande vive où elle coupe une planète)
  if (shR > 0.0 && shA > 0.0 && rhoS < shR) {
    float z = sqrt(shR * shR - rhoS * rhoS);
    float a = z / shR;                                  // |N·V|
    float rim = 0.5 * pow(min(3.0 * a, 1.33 * (1.0 - a)), 3.0);
    vec3 q = ro + rd * tcS - pSun;
    for (int f = 0; f < 2; f++) {
      float tsh = tcS + (f == 0 ? -z : z);
      vec3 n = normalize(q + rd * (f == 0 ? -z : z));
      vec2 uv = vec2(atan(n.x, n.z) / TAU + 0.5, asin(clamp(n.y, -1.0, 1.0)) / PI + 0.5);
      vec3 tx = texture(shockTex, uv * vec2(4.0, 2.0)).rgb;
      float band = bt < 1e8 ? 1.0 - clamp(abs(bt - tsh) / 500.0, 0.0, 1.0) : 0.0;
      if (tsh < 0.0) continue;                         // derrière la caméra
      float I = rim * (tsh < bt ? 1.0 : 0.0) + 9.0 * a * a * band * band * band;
      col += I * tx * vec3(1.046, 1.008, 2.44) * shA;
    }
  }

  // (fondu de début et de fin, bloom et passage en sRGB : passe finale, voir post.glsl)
  fragColor = vec4(col, 1.0);
}
