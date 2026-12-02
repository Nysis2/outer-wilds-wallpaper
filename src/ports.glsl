// ============================================================================
//  ports.glsl — portages GLSL 330 des shaders d'Outer Wilds utilisés par les
//  « DistantProxy » (vus de loin).  Source : bytecode DXBC du jeu (build Windows
//  2019.4.39f1 lancé via Proton), décompilé avec vkd3d-compiler + spirv-cross,
//  voir shaders/Outer_Wilds_*.glsl (asm D3D annoté avec les noms des uniformes).
//
//  Ce fichier est une BIBLIOTHÈQUE : on l'inclut (concaténation de chaînes en
//  Python) dans mesh_port.frag (matériaux opaques) et shell_port.frag
//  (atmosphères / brouillards / effets transparents).
//
//  Conventions de notre moteur :
//    - monde = repère Unity (main gauche, Y en haut), Soleil à l'origine ;
//    - wp  = position monde du fragment, center = centre de l'astre,
//      bodyScale = facteur d'agrandissement de sim.SCALE_OF (les rayons des
//      shaders sont en mètres du jeu -> on divise les distances par bodyScale) ;
//    - lp  = position du sommet dans le repère du maillage (avant M) ;
//    - camDir = direction de visée (caméra orthographique) ;
//    - L_col = couleur*intensité du Soleil (valeurs « gamma » de sim.py).
//
//  ESPACE COULEUR : le projet Unity est en LINÉAIRE (les shaders utilisent
//  unity_ColorSpaceDouble = 4.59479380 = 2^2.2).  Toutes les fonctions ci-dessous
//  travaillent en linéaire : textures d'albédo décodées sRGB->linéaire, lumière
//  linéaire, sortie linéaire HDR.  Le passage en « espace écran » se fait UNE
//  fois, dans composite.frag (pow(c, 1/2.2) sur meshCol), voir specs.
// ============================================================================

const float PI = 3.14159265;
const float CS_DOUBLE = 4.59479380;          // unity_ColorSpaceDouble (linéaire)

// ---------------------------------------------------------------- utilitaires
vec3 toLinear(vec3 c) { return pow(max(c, 0.0), vec3(2.2)); }
vec4 texA(sampler2D s, vec2 uv) {             // texture d'albédo (sRGB)
  vec4 t = texture(s, uv); t.rgb = toLinear(t.rgb); return t;
}
vec2 stUV(vec2 uv, vec4 st) { return uv * st.xy + st.zw; }
// Beaucoup de shaders OW utilisent _ST.zw comme VITESSE de défilement (u/s) :
//   uv * ST.xy + ST.zw * _Time.y  (nuages : uv + ST.zw*t puis * ST.xy)
vec2 stScroll(vec2 uv, vec4 st, float t) { return uv * st.xy + st.zw * t; }

// UnpackScaleNormal de Unity (DXT5nm/AG ou RGB) + échelle
vec3 unpackN(vec4 p, float scale) {
  p.x *= p.w;
  vec3 n; n.xy = (p.xy * 2.0 - 1.0) * scale;
  n.z = sqrt(max(0.0, 1.0 - min(dot(n.xy, n.xy), 1.0)));
  return n;
}
vec3 tangentToWorld(vec3 tn, vec3 N, vec4 T) {
  vec3 Tn = normalize(T.xyz - N * dot(N, T.xyz));
  vec3 B = cross(N, Tn) * (T.w < 0.0 ? -1.0 : 1.0);
  return normalize(Tn * tn.x + B * tn.y + N * tn.z);
}

// Mélange « HEIGHT_FILL » des terrains OW (Vertex Color 3x/4x, TH Surface,
// Geode, Comet) : le canal de couleur de sommet « remplit » la texture selon
// sa hauteur (canal alpha).  hCur = hauteur courante, hOv = hauteur overlay.
float owHeightFill(float mask, float hCur, float hOv, float blend) {
  float inv = 1.0 - hOv;
  float t = clamp((mask - min(inv, hCur)) / max(abs(hCur - inv), 1e-3), 0.0, 1.0);
  return clamp((t - blend) / (1.0 - blend), 0.0, 1.0);
}
// 3e overlay de TH Surface : sat(mask / (1-h)) puis blend
float owHeightFillSimple(float mask, float hOv, float blend) {
  float t = clamp(mask / max(1.0 - hOv, 1e-3), 0.0, 1.0);
  return clamp((t - blend) / (1.0 - blend), 0.0, 1.0);
}

// ---------------------------------------------------------- BRDF Unity (BRDF1)
// UnityStandardBRDF.cginc / BRDF1_Unity_PBS, tel que compilé dans le jeu.
// ambient = lumière indirecte diffuse (le jeu : RenderSettings ambient = NOIR,
// aucune sonde -> 0 ; on laisse un paramètre pour le confort visuel).
vec3 owBRDF(vec3 albedo, float metallic, float smoothness, float occlusion,
            vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 ambient) {
  vec3 specColor = mix(vec3(0.04), albedo, metallic);
  float oneMinusRefl = 0.96 * (1.0 - metallic);
  vec3 diffColor = albedo * oneMinusRefl;
  float pr = 1.0 - smoothness;                    // perceptual roughness
  float a = max(pr * pr, 0.002);
  // Anticrénelage des reflets (écart, nico 08/11) : là où la normale varie beaucoup d'un
  // pixel à l'autre (petits reliefs vus de loin), le reflet est élargi au lieu de
  // s'allumer et s'éteindre au gré des pixels (méthode Kaplanyan/Tokuyoshi sur α²).
  vec3 dnx = dFdx(N), dny = dFdy(N);
  float kr = min(2.0 * 0.25 * (dot(dnx, dnx) + dot(dny, dny)), 0.18);
  a = sqrt(min(a * a + kr, 1.0));
  vec3 H = normalize(L + V);
  float nl = clamp(dot(N, L), 0.0, 1.0);
  float nv = abs(dot(N, V));
  float nh = clamp(dot(N, H), 0.0, 1.0);
  float lh = clamp(dot(L, H), 0.0, 1.0);
  // Disney diffuse
  float fd90 = 0.5 + 2.0 * lh * lh * pr;
  float lightScatter = 1.0 + (fd90 - 1.0) * pow(1.0 - nl, 5.0);
  float viewScatter  = 1.0 + (fd90 - 1.0) * pow(max(1.0 - nv, 0.0), 5.0);
  float diffuseTerm = lightScatter * viewScatter * nl;
  // Smith joint GGX + GGX
  float lambdaV = nl * (nv * (1.0 - a) + a);
  float lambdaL = nv * (nl * (1.0 - a) + a);
  float vis = 0.5 / (lambdaV + lambdaL + 1e-5);
  float a2 = a * a;
  float d = (nh * a2 - nh) * nh + 1.0;
  float D = a2 / PI / (d * d + 1e-7);
  // plafonné : sur les maillages lointains très simplifiés, un reflet d'un pixel à ×50 faisait une étincelle
  // dans le bloom (Sombronces, 28/10) ; au-dessus de 1,5 il ne se voit que comme un point qui brille trop
  float specTerm = min(max(0.0, vis * D * PI * nl), 1.5);
  if (dot(specColor, specColor) == 0.0) specTerm = 0.0;
  vec3 F = specColor + (1.0 - specColor) * pow(1.0 - lh, 5.0);
  vec3 col = diffColor * (ambient * occlusion + lightCol * diffuseTerm)
           + specTerm * lightCol * F;
  return col;
}

// ============================================================================
//  MATÉRIAUX OPAQUES — chaque fonction renvoie albedo/normal/smoothness/etc.
//  dans une struct, l'éclairage est fait par owBRDF (sauf exceptions).
// ============================================================================
struct Surf {
  vec3 albedo;      // linéaire
  vec3 N;           // normale monde (après normal maps)
  float smth;
  float metal;
  float occl;
  vec3 emission;    // linéaire, ajoutée après éclairage
};

// --- Standard (Unity Standard + variantes OW _VERTEXCOLORALBEDO / _VERTEXOCCLUSION)
// mainT = texA(_MainTex) ; bump = texture(_BumpMap) ; mg = texture(_MetallicGlossMap)
// emis = texA(_EmissionMap) (blanc si absente) ; flags = keywords du matériau.
Surf portStandard(vec4 mainT, vec4 color, vec4 vc, bool vcAlbedo, bool vcOcclusion,
                  bool hasBump, vec4 bump, float bumpScale, vec3 N0, vec4 tang,
                  bool hasMetalMap, vec4 mg, float metallic, float glossiness, float glossMapScale,
                  bool smoothFromAlbedoA, bool hasEmission, vec3 emisTex, vec3 emissionColor,
                  bool hasDetailX2, vec3 detailAlb) {
  Surf s;
  s.albedo = mainT.rgb * toLinear(color.rgb);
  if (vcAlbedo) s.albedo *= toLinear(vc.rgb);
  if (hasDetailX2) s.albedo *= detailAlb * CS_DOUBLE;       // _DETAIL_MULX2
  if (hasMetalMap) { s.metal = mg.r; s.smth = (smoothFromAlbedoA ? mainT.a : mg.a) * glossMapScale; }
  else { s.metal = metallic; s.smth = (smoothFromAlbedoA ? mainT.a * glossMapScale : glossiness); }
  s.N = hasBump ? tangentToWorld(unpackN(bump, bumpScale), N0, tang) : N0;
  s.occl = vcOcclusion ? vc.a : 1.0;
  s.emission = hasEmission ? emisTex * toLinear(emissionColor) : vec3(0.0);
  return s;
}

// --- Outer Wilds/Blended/Terrain/Vertex Color 3x / 4x  (mode HEIGHT_FILL)
// tex0..3 = texA(_MainTex/_OverlayNTex) (alpha = hauteur), bmp0..3 = normales.
// R,G,B de la couleur de sommet = masques des overlays 1,2,3 ; A = occlusion
// si _VERTEXOCCLUSION.  Pas d'émission dans la variante FORWARDBASE du jeu.
Surf portVCBlend(int nOv, vec4 tex0, vec4 tex1, vec4 tex2, vec4 tex3,
                 vec4 c0, vec4 c1, vec4 c2, vec4 c3, vec4 blend /*_Overlay1..3Blend, -*/,
                 vec4 gloss /*_Glossiness,_Overlay1..3Glossiness*/,
                 vec4 bmp0, vec4 bmp1, vec4 bmp2, vec4 bmp3, vec4 bscale,
                 vec4 vc, bool vcOcclusion, vec3 N0, vec4 tang) {
  Surf s;
  float h = tex0.a * c0.a;
  vec3 alb = tex0.rgb * toLinear(c0.rgb);
  vec3 tn = unpackN(bmp0, bscale.x);
  float sm = gloss.x;
  float t1 = owHeightFill(vc.r, h, tex1.a * c1.a, blend.x);
  alb = mix(alb, tex1.rgb * toLinear(c1.rgb), t1); h = mix(h, tex1.a * c1.a, t1);
  tn = mix(tn, unpackN(bmp1, bscale.y), t1); sm = mix(sm, gloss.y, t1);
  float t2 = owHeightFill(vc.g, h, tex2.a * c2.a, blend.y);
  alb = mix(alb, tex2.rgb * toLinear(c2.rgb), t2); h = mix(h, tex2.a * c2.a, t2);
  tn = mix(tn, unpackN(bmp2, bscale.z), t2); sm = mix(sm, gloss.z, t2);
  if (nOv > 2) {
    float t3 = owHeightFill(vc.b, h, tex3.a * c3.a, blend.z);
    alb = mix(alb, tex3.rgb * toLinear(c3.rgb), t3);
    tn = mix(tn, unpackN(bmp3, bscale.w), t3); sm = mix(sm, gloss.w, t3);
  }
  s.albedo = alb; s.N = tangentToWorld(normalize(tn), N0, tang);
  s.smth = sm; s.metal = 0.0; s.occl = vcOcclusion ? vc.a : 1.0; s.emission = vec3(0.0);
  return s;
}

// --- Outer Wilds/Environment/Timber Hearth/Surface (sol d'Âtrebois vu de loin)
// Comme VC 4x, mais : overlay 2 = _Overlay2Tex * _Overlay2DetailAlbedo * 4.59
// (détail x2), overlay 3 = remplissage simple vc.b/(1-h3).
Surf portTHSurface(vec4 tex0, vec4 tex1, vec4 tex2, vec4 det2, vec4 tex3,
                   vec4 c0, vec4 c1, vec4 c2, vec4 c3, vec4 blend, vec4 gloss,
                   vec4 bmp0, vec4 bmp1, vec4 bmp2, vec4 bmp3, vec4 bscale,
                   vec4 vc, vec3 N0, vec4 tang) {
  Surf s;
  float h = tex0.a;
  vec3 alb = tex0.rgb * toLinear(c0.rgb);
  vec3 tn = unpackN(bmp0, bscale.x); float sm = gloss.x;
  float t1 = owHeightFill(vc.r, h, tex1.a, blend.x);
  alb = mix(alb, tex1.rgb * toLinear(c1.rgb), t1); h = mix(h, tex1.a, t1);
  tn = mix(tn, unpackN(bmp1, bscale.y), t1); sm = mix(sm, gloss.y, t1);
  float t2 = owHeightFill(vc.g, h, tex2.a, blend.y);
  alb = mix(alb, tex2.rgb * det2.rgb * toLinear(c2.rgb) * CS_DOUBLE, t2);
  tn = mix(tn, unpackN(bmp2, bscale.z), t2); sm = mix(sm, gloss.z, t2);
  float t3 = owHeightFillSimple(vc.b, tex3.a, blend.z);
  alb = mix(alb, tex3.rgb * toLinear(c3.rgb), t3);
  tn = mix(tn, unpackN(bmp3, bscale.w), t3); sm = mix(sm, gloss.w, t3);
  s.albedo = alb; s.N = tangentToWorld(normalize(tn), N0, tang);
  s.smth = sm; s.metal = 0.0; s.occl = 1.0; s.emission = vec3(0.0);
  return s;
}

// --- Outer Wilds/Environment/Brittle Hollow/Geode Fragment (croûte de Cave-Creuse)
// Couleur de sommet : R = dessus « surface » (bleu nuit, _SurfaceColor),
// B = facettes cristal (n'agit que sur la normale et la brillance).
// _DetailAlbedoMap absent -> gris 0.5 sRGB (x 4.59 = neutre) : on l'ignore.
Surf portGeode(vec4 side /*texA _MainTex*/, vec4 top /*texA _SurfaceAlbedoTex*/,
               vec4 color, vec4 surfColor, float surfBlend, float crystalBlend,
               vec3 gl /*_Glossiness,_SurfaceGlossiness,_CrystalGlossiness*/,
               vec4 bSide, vec4 bTop, vec4 bCrys, vec3 bscale /*_BumpScale,_SurfaceBumpScale,_CrystalBumpScale*/,
               vec4 vc, vec3 N0, vec4 tang) {
  Surf s;
  float hS = side.a * color.a, hT = top.a * surfColor.a;
  float t = owHeightFill(vc.r, hS, hT, surfBlend);
  vec3 alb = mix(side.rgb * toLinear(color.rgb), top.rgb * toLinear(surfColor.rgb), t);
  float h = mix(hS, hT, t);
  float c = clamp(vc.b / max(abs(h), 1e-3), 0.0, 1.0);
  c = clamp((c - crystalBlend) / (1.0 - crystalBlend), 0.0, 1.0);
  vec3 tn = mix(unpackN(bSide, bscale.x), unpackN(bTop, bscale.y), t);
  tn = mix(tn, unpackN(bCrys, bscale.z), c);
  s.albedo = alb; s.N = tangentToWorld(normalize(tn), N0, tang);
  s.smth = mix(mix(gl.x, gl.y, t), gl.z, c);
  s.metal = c;          // le jeu : spec colorée _OW_BRDFSpecColorArray[0] (Geode) sur les cristaux
  s.occl = 1.0; s.emission = vec3(0.0);
  return s;
}

// --- Outer Wilds/Environment/Comet/Proxy (L'Intrus)
// vc.r = schiste (_MainTex) vs glace, vc.g = neige (_SnowAlbedoTex), vc.b =
// teinte _SnowColor sur la neige.  Glace = « métal » à spec colorée
// (_OW_BRDFSpecColorArray[3], Ice : valeur non retrouvée, ~ bleu très clair).
Surf portComet(vec4 shale /*texA*/, vec4 snow /*texA*/, vec4 color, vec4 snowColor,
               float blendShale, float snowBlend, vec3 gl /*_Glossiness,_IceGlossiness,_SnowGlossiness*/,
               vec4 bShale, vec4 bIce, vec4 bSnow, vec3 bscale /*_BumpScale,_IceBumpScale,_SnowBumpScale*/,
               vec4 vc, vec3 N0, vec4 tang, out float iceMask) {
  Surf s;
  float hSh = shale.a * color.a;
  float t1 = clamp(vc.r / max(1.0 - hSh, 1e-3), 0.0, 1.0);
  t1 = clamp((t1 - blendShale) / (1.0 - blendShale), 0.0, 1.0);           // schiste
  float t2 = owHeightFill(vc.g, t1 * hSh, snow.a, snowBlend);             // neige
  vec3 base = shale.rgb * toLinear(color.rgb);
  vec3 sn = snow.rgb * mix(vec3(1.0), toLinear(snowColor.rgb), vc.b);
  s.albedo = mix(base, sn, t2);
  vec3 tn = mix(unpackN(bIce, bscale.y), unpackN(bShale, bscale.x), t1);
  tn = mix(tn, unpackN(bSnow, bscale.z), t2);
  s.N = tangentToWorld(normalize(tn), N0, tang);
  s.smth = mix(mix(gl.y, gl.x, t1), gl.z, t2);
  iceMask = (1.0 - t1) * (1.0 - t2);
  s.metal = 0.0; s.occl = vc.a; s.emission = vec3(0.0);
  return s;
}

// --- Outer Wilds/Blended/Angle+Altitude (glaciers de Cave-Creuse, Station du
// Trou blanc).  angle = dot(normalize(lp), nLocal) : la neige recouvre les
// faces tournées vers l'extérieur.  Pas d'émission (la variante du jeu n'en a pas,
// malgré _EmissionColor sur le matériau).
Surf portGlacier(vec4 ice /*texA _MainTex*/, vec4 snow /*texA _OverlayMainTex*/, vec4 color, vec4 ovColor,
                 float angleCut, float angleW, float heightW, float angleDot,
                 vec4 bIce, vec4 bSnow, vec2 bscale, vec2 gl /*_Glossiness, _OverlayGlossiness*/,
                 vec4 mgIce, vec4 mgSnow, bool hasMG, vec3 N0, vec4 tang) {
  Surf s;
  float a = clamp((angleDot - (angleCut - angleW * 0.5)) / max(angleW, 1e-4), 0.0, 1.0);
  float t = clamp((a + snow.a * ovColor.a - 1.0 - ice.a * color.a) / max(heightW, 1e-4) + 0.0, 0.0, 1.0);
  // NB : le jeu fait exactement sat((a + hSnow - 1 - hIce) / _HeightBlendWidth)
  s.albedo = mix(ice.rgb * toLinear(color.rgb), snow.rgb * toLinear(ovColor.rgb), t);
  vec3 tn = mix(unpackN(bIce, bscale.x), unpackN(bSnow, bscale.y), t);
  s.N = tangentToWorld(normalize(tn), N0, tang);
  float smI = hasMG ? mgIce.a * gl.x : gl.x, smS = hasMG ? mgSnow.a * gl.y : gl.y;
  s.smth = mix(smI, smS, t); s.metal = 0.0; s.occl = 1.0; s.emission = vec3(0.0);
  return s;
}

// --- Outer Wilds/Environment/Giant's Deep/Cloud Layer Top (Léviathe, Lune quantique)
// Opaque (queue Geometry-5), cull off.  Éclairage spécial : diffuse Disney
// avec rugosité 1 + transmission (lumière qui traverse le bord des nuages).
// uv = UV0 du maillage GeodesicSphere12k_sphereUV ; lp = sommet (rayon 1).
//   base  = _BaseHeightTex( (uv + ST.zw*t) * ST.xy )   (ST.zw = vitesse !)
//   over  = _OverlayHeightTex( (uv + ST.zw*t) * ST.xy )
//   h     = |base.r - over.r * (1 - base.a)| ; ramp = _RampTex(h,h)
//   alb   = _MainTex.rgb * ramp * 4.59 ; capuchons polaires _CapTex tournant
//           à _CapParams.y * PI rad/s, uv = rot(lp.xz / _CapParams.x)*.5+.5
vec3 cloudsCapUV(vec3 lp, vec4 capParams, float t, out vec2 uvN, out vec2 uvS) {
  float an = capParams.y * t * PI;
  float s = sin(an), c = cos(an);
  vec2 p = lp.xz / capParams.x;
  uvN = vec2(c * p.x - s * p.y, s * p.x + c * p.y) * 0.5 + 0.5;
  vec2 q = p * vec2(-1.0, 1.0);
  uvS = vec2(c * q.x - s * q.y, s * q.x + c * q.y) * 0.5 + 0.5;
  return vec3(lp.y > 0.0 ? 1.0 : 0.0, lp.y > 0.0 ? 0.0 : 1.0, 0.0);
}
// main = texA(_MainTex, stUV(uv,_MainTex_ST)) ; base/over = textures de hauteur (linéaires)
// ramp = texA(_RampTex, vec2(h,h)) ; capN/capS = texA(_CapTex, uvN/uvS)
vec3 shadeClouds(vec3 mainRGB, vec3 rampRGB, vec4 capN, vec4 capS, vec3 hemi,
                 vec3 Nface, vec3 V, vec3 L, vec3 lightCol,
                 float transThick, float transAmb, float transPow, float transDist) {
  vec3 alb = mainRGB * rampRGB * CS_DOUBLE;
  alb = mix(alb, capN.rgb, capN.a * hemi.x);
  alb = mix(alb, capS.rgb, capS.a * hemi.y);
  vec3 N = Nface;                                   // normale du cap ignorée (petite)
  float rim = pow(max(1.0 - dot(V, N), 0.0), 4.0);   // max : dot = 1,0000001 de face -> NaN (flash blanc)
  float thick = max(rim, 0.01) * transThick;
  float nl = clamp(dot(N, L), 0.0, 1.0), nv = abs(dot(N, V));
  vec3 H = normalize(L + V); float lh = clamp(dot(L, H), 0.0, 1.0);
  float fd90m1 = 2.0 * lh * lh - 0.5;                // rugosité 1 (smoothness 0)
  float diff = (1.0 + fd90m1 * pow(1.0 - nl, 5.0)) * (1.0 + fd90m1 * pow(max(1.0 - nv, 0.0), 5.0)) * nl;
  float spec = nl * 0.5 / (nv + nl + 1e-5) * (0.04 + 0.96 * pow(1.0 - lh, 5.0));
  vec3 col = alb * lightCol * diff + lightCol * spec;
  float tr = pow(clamp(dot(V, -(L + N * transDist)), 0.0, 1.0), transPow) + transAmb;
  col += lightCol * alb * tr * thick;
  return col;
}

// --- Outer Wilds/Environment/Lava Sphere (cœur de Cave-Creuse, Lanterne)
// dist = distance au centre en mètres du jeu ; dir = normalize(lp).
// data = _DataMap échantillonnée en UV sphériques (atan2/acos), rg = flux, b = hauteur.
vec2 lavaSphereUV(vec3 d) {
  return vec2(atan(d.x, -d.z) / (2.0 * PI) + 0.5, acos(clamp(-d.y, -1.0, 1.0)) / PI);
  // NB : l'asm fait atan2(x,z)/2PI+.5 et (PI/2 - asin(y))/PI+.5 ; à recaler
  // visuellement si la carte paraît décalée (l'effet de loin est peu sensible).
}
// Renvoie la couleur finale (éclairage simple + émission), flowTime = _Time.y*_FlowSpeed
vec3 shadeLava(sampler2D mainTex, vec4 mainST, sampler2D bumpTex, float bumpScale,
               vec3 data, float dist, vec2 uv, float t,
               float heightScale, float flowDepthFalloff, float flowScale, float flowSpeed,
               float texHeight, float edgeFade, float texGlow,
               vec4 color, vec3 emissionColor, vec3 N0, vec4 tang, vec3 V, vec3 L, vec3 lightCol, float gloss) {
  float depth = dist - data.b * heightScale;
  float fs = 1.0 - clamp(depth / flowDepthFalloff, 0.0, 1.0); fs *= fs;
  vec2 flow = (data.rg * vec2(-2.0, 2.0) + vec2(1.0, -1.0)) * flowScale * fs;
  float ft = flowSpeed * t * 0.25;
  float p0 = fract(ft + 0.5), p1 = fract(ft);
  float w = abs((0.5 - p0) * 2.0);
  vec2 uvm = uv * mainST.xy + mainST.zw * t;
  vec4 a0 = texA(mainTex, uvm - flow * p0), a1 = texA(mainTex, uvm - flow * p1);
  vec4 tx = mix(a0, a1, w);
  vec3 tn = mix(unpackN(texture(bumpTex, uvm - flow * p0), bumpScale),
                unpackN(texture(bumpTex, uvm - flow * p1), bumpScale), w);
  float g = 1.0 - clamp((depth + (tx.a * 2.0 - 1.0) * texHeight) / edgeFade, 0.0, 1.0);
  float g2 = g * g;
  tn = normalize(mix(tn, vec3(0, 0, 1), g2));
  float glow = g2 + clamp(1.0 - tx.a - texGlow, 0.0, 1.0);
  vec3 N = tangentToWorld(tn, N0, tang);
  vec3 alb = tx.rgb * toLinear(color.rgb);
  vec3 col = owBRDF(alb, 0.0, gloss, 1.0, N, V, L, lightCol, vec3(0.0));
  return col + toLinear(emissionColor) * glow;   // _EmissionColor HDR (1.99,0.15,0) -> linéaire
}

// ============================================================================
//  COQUILLES TRANSPARENTES (dessinées APRÈS les opaques, sans écrire la profondeur)
// ============================================================================

// Intersection rayon / sphère centrée à l'origine. Renvoie (tNear, tFar), tNear>tFar si raté.
vec2 raySphere(vec3 o, vec3 d, float R) {
  float b = dot(o, d), c = dot(o, o) - R * R, h = b * b - c;
  if (h < 0.0) return vec2(1e9, -1e9);
  h = sqrt(h); return vec2(-b - h, -b + h);
}

// --- Outer Wilds/Atmospherics/Atmosphere (Low) [et Atmosphere Glow (Low) du Soleil]
// Diffusion Rayleigh/Mie façon O'Neil, 25 échantillons, version « proxy » du jeu.
// Blend One One (additif), Cull Front, ZWrite Off, queue Background
// => dans le jeu la planète opaque recouvre le halo : seul l'anneau autour de
//    la silhouette (et un léger voile par-dessus via Fog (Far)) est visible.
// o = point du rayon (repère astre, mètres du jeu), D = direction du rayon,
// skyColor = toLinear(_SkyColor) (Unity linéarise les couleurs de matériau),
// Ls = direction vers le Soleil depuis le centre.
// glowMode = true pour « Atmosphere Glow » (Soleil) : la « lumière » vient du
// centre (Ls remplacé par la direction du point), Km ignoré.
vec3 owAtmosphere(vec3 o, vec3 D, vec3 Ls, vec3 skyColor, float Rin, float Rout,
                  float Kr, float Km, float g, float sunI, bool glowMode) {
  vec2 tt = raySphere(o, D, Rout);
  if (tt.x > tt.y) return vec3(0.0);
  float t0 = tt.x;          // caméra orthographique « à l’infini » : on part de l’entrée de la sphère
  float seg = (tt.y - t0) / 25.0;
  float thick = Rout - Rin;
  float sl = seg / thick;
  vec3 atten = skyColor * (Kr * 4.0 * PI) + Km * 4.0 * PI;
  vec3 acc = vec3(0.0);
  vec3 p = o + D * (t0 + seg * 0.5);
  for (int i = 0; i < 25; i++) {
    float h = length(p);
    vec3 n = p / h;
    float dens = exp(-abs((h - Rin) / thick) * 5.0);
    vec3 Lp = glowMode ? normalize(o + D * tt.y) : Ls;   // glow : dir. du point de sortie (≈ normalize(P))
    float od = dens * pow(max(1.0 - dot(Lp, n), 0.0), 3.0);
    acc += dens * exp(-atten * od) * sl;
    p += D * seg;
  }
  vec3 Lf = glowMode ? normalize(o + D * tt.y) : Ls;
  float c = dot(Lf, -D);
  float ray = 0.75 + 0.75 * c * c;
  vec3 col = ray * acc * (acc * skyColor * Kr * sunI);
  if (!glowMode) {
    float g2 = g * g;
    float mie = 1.5 * (1.0 - g2) / (2.0 + g2) * (1.0 + c * c) / pow(1.0 + g2 - 2.0 * g * c, 1.5);
    col += mie * acc * Km * sunI;
  }
  return col;
}

// --- Outer Wilds/Atmospherics/Fog (Far)  — brouillard « de loin » des planètes
// Blend SrcAlpha OneMinusSrcAlpha, Cull Front, ZTest Greater (= recouvre la
// géométrie), ZWrite Off, queue Background-1.
// La densité intégrée vient d'une table 3D 64³ précalculée (_FogTex) :
//   u = 0.5 + 0.5*dot(normalize(P), normalize(C))  (P = point de la face arrière, C = caméra)
//   v = |C| / _Radius  (caméra dehors -> bloqué à 1 : on utilise la tranche v=1,
//       exportée en 2D dans shaders/fog_lut/<mat>.png, x = u, y = w)
//   w = 1 - f', f = fraction de la corde parcourue avant de toucher la géométrie,
//       f' = f + _CenterHack*(sqrt(f) - f)
// densité = (lut.r + lut.g/255) / (lut.b + lut.a/255)
// couleur = _ColorRampTex(c,c).rgb * _Tint.rgb, c = 0.5+0.5*dot(dirSoleil, normalize(S))
//   (S = point de la scène derrière ; pour le ciel on prend le point de sortie)
// alpha = min(1, (densité * ramp.a * _Tint.a * _Density)^_DensityExp)
vec4 owFogFar(sampler2D lut, sampler2D ramp, bool hasRamp,
              vec3 o, vec3 D, float tScene /*distance le long du rayon depuis o, 1e9 = ciel*/,
              vec3 Ls, float radius, float density, float densityExp, vec4 tint, float centerHack,
              vec3 Cdir /*direction centre -> caméra (normalisée)*/) {
  vec2 tt = raySphere(o, D, radius);
  if (tt.x > tt.y) return vec4(0.0);
  float chord = tt.y - tt.x;
  float f = clamp((tScene - tt.x) / chord, 0.0, 1.0);
  f = f + centerHack * (sqrt(f) - f);
  vec3 P = o + D * tt.y;                       // face arrière
  float u = 0.5 + 0.5 * dot(normalize(P), Cdir); // jeu : normalize(caméra - centre)
  // Textures du jeu : Clamp, bilinéaire, SANS mipmaps (notre chargeur les met en
  // Repeat + mipmaps : on lit le niveau 0 et on borne à l'intérieur des texels de bord).
  vec2 hl = 0.5 / vec2(textureSize(lut, 0));
  vec4 l = textureLod(lut, clamp(vec2(u, 1.0 - f), hl, 1.0 - hl), 0.0);
  float dens = (l.r + l.g / 255.0) / max(l.b + l.a / 255.0, 1e-4);
  vec3 S = (tScene < tt.y) ? (o + D * tScene) : P;
  float c = 0.5 + 0.5 * dot(Ls, normalize(S));
  vec2 hr = 0.5 / vec2(textureSize(ramp, 0));
  vec4 rc = vec4(1.0);
  if (hasRamp) { rc = textureLod(ramp, clamp(vec2(c), hr, 1.0 - hr), 0.0); rc.rgb = toLinear(rc.rgb); }
  float a = min(pow(max(dens * rc.a * tint.a * density, 0.0), densityExp), 1.0);
  return vec4(rc.rgb * toLinear(tint.rgb), a);
}

// --- Outer Wilds/Effects/Volumetric Light (brume lumineuse de Sombronces)
// Blend One One, Cull Off, ZWrite Off.  Couleur = _MainTex * _Color * couleurSommet
// * |dot(N,V)|^_AngleFade * fondu près de la géométrie (_GeomFadeDist).
vec3 owVolumetricLight(vec4 mainT /*texA*/, vec4 color, vec4 vc, vec3 N, vec3 V,
                       float angleFade, float sceneGap, float geomFadeDist) {
  vec4 c = mainT * vec4(toLinear(color.rgb), color.a) * vc;
  float k = pow(abs(dot(normalize(N), V)), angleFade);
  k *= clamp(sceneGap / geomFadeDist, 0.0, 1.0);
  return c.rgb * c.a * k;
}

// --- Outer Wilds/Effects/Flame (queues de l'Intrus)
// Blend SrcAlpha One (additif pondéré), Cull Off.  Sommets déplacés par
// _NoiseTex(uv.x, uv.y + t*_NoiseSpeed)*2-1 * _NoiseMagnitude * vc.a.
// mainT = texA(_MainTex, uv*ST) ; mask = texture(_MaskTex, uv*ST.xy + ST.zw*t)
vec4 owFlame(vec4 mainT, float maskA, vec4 color, float maskWidth, float ndv,
             float sceneGap, float geomFadeDist) {
  float a = clamp((mainT.a - maskA) / maskWidth, 0.0, 1.0) * color.a;
  a *= clamp(sceneGap / geomFadeDist, 0.0, 1.0) * abs(ndv);
  return vec4(mainT.rgb * toLinear(color.rgb), a);
}
