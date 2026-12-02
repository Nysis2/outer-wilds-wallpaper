"""Traduction matériau Unity (entrée de proxies.json) -> uniformes de mesh_port.frag / shell_port.frag.

Usage côté moteur (voir specs/planet_materials.md, « Intégration ») :
    import ports_bind as pb
    b = pb.bind_opaque(mat)          # ou None si le matériau va dans la passe coquilles
    b["mode"], b["flags"], b["tex"] = {sampler: (clé_texture, ST)}, b["C"] = 4 vec4, b["P"] = 6 vec4
    s = pb.bind_shell(mat, node_name) # pour les coquilles (atmosphère, brouillard, effets)
Clés de textures : nom de propriété Unity -> fichier PNG de proxies/ (tex["_MainTex"]["file"]).
Les valeurs par défaut reprennent les Properties des shaders du jeu.
"""

SAMPLERS = ("tMain", "tBump", "tEmis", "tMetal", "tO1", "tO2", "tO3", "tB1", "tB2", "tB3", "tX1", "tX2")
ST_INDEX = {n: i for i, n in enumerate(SAMPLERS)}

MODES = {"standard": 0, "vcblend": 1, "geode": 2, "clouds": 3, "lava": 4, "comet": 5,
         "glacier": 6, "unlit": 7, "thsurface": 8, "sandcolumn": 9, "cloudwall": 10}

# Œil de l'univers, disque de nuages (Cloud Wall) : dans sa scène, il n'est éclairé que par
# ses propres lumières (lumière directionnelle du DistantSun désactivée) : Light_CloudEdge,
# projecteur 750 m au-dessus du centre (0,90 ; 0,905 ; 1,015) × 0,2, portée 4000 m, les éclairs
# (eye_lightning.py), quelques lampes dans l'entonnoir (cachées par la planète) et AmbientLight_EYE.
# Ici : le projecteur avec l'atténuation du jeu, mais plus fort (jeu ≈ 0,03 linéaire au centre,
# ici 0,8) pour que le disque reste lisible entre deux éclairs ; plus un fond violet.
EYE_LIGHT_POS = (0.0, 750.0, 0.0)
EYE_LIGHT_RANGE = 4000.0
EYE_LIGHT_COL = (0.88 * 0.8, 0.85 * 0.8, 1.0 * 0.8)
EYE_AMBIENT = (0.866 * 0.05, 0.0, 1.0 * 0.05)
# Bord du disque de nuages (contour carré du maillage, inscrit dans 4,28 km) : fondu au noir (m)
EYE_FADE = (2600.0, 4200.0)

# Shaders dessinés dans la passe coquilles (transparents) et non dans la passe opaque
SHELL_SHADERS = {
    "Outer Wilds/Atmospherics/Atmosphere (Low)": 0,
    "Outer Wilds/Atmospherics/Atmosphere Glow (Low)": 1,
    "Outer Wilds/Atmospherics/Fog (Far)": 2,
    "Outer Wilds/Effects/Volumetric Light": 3,
    "Outer Wilds/Effects/Flame": 4,
}

# LUT 3D du brouillard (tranche v=1 exportée dans shaders/fog_lut/<matériau>.png)
FOG_LUT = {m: f"fog_lut/{m}.png" for m in (
    "Fog_TH_mat", "Fog_GD_mat", "Fog_BH_mat", "Fog_HGTA_mat", "Fog_HGTB_mat",
    "Fog_QM_DistantProxy_mat", "Fog_SUN_mat")}


def material_mode(sh):
    if sh in SHELL_SHADERS: return None
    if "Vertex Color" in sh: return "vcblend"
    if "Timber Hearth/Surface" in sh: return "thsurface"
    if "Geode" in sh: return "geode"
    if "Cloud Layer" in sh: return "clouds"
    if "Lava Sphere" in sh: return "lava"
    if "Eye of the Universe/Cloud Wall" in sh: return "cloudwall"
    if "Comet/Proxy" in sh: return "comet"
    if "Angle+Altitude" in sh: return "glacier"
    if "Sand Column" in sh: return "sandcolumn"
    if sh.startswith("Unlit"): return "unlit"
    return "standard"     # Standard, Standard (Detail Blend), (BRDF Lookup), Gravity Crystal


def _kw(m):
    k = m.get("keywords") or ""
    return set(k if isinstance(k, list) else k.split())


def bind_opaque(m):
    sh = m.get("shader") or ""
    mode = material_mode(sh)
    if mode is None: return None
    tx, cl, fl, kw = m.get("textures", {}), m.get("colors", {}), m.get("floats", {}), _kw(m)
    f = lambda k, d=0.0: float(fl.get(k, d))
    c = lambda k, d=(1, 1, 1, 1): list(cl.get(k, d))
    tex = {}

    def T(prop, sampler):
        t = tx.get(prop)
        if t: tex[sampler] = (t["file"], tuple(t["scale"]) + tuple(t["offset"]))

    C = [[1, 1, 1, 1]] * 4
    P = [[0, 0, 0, 0]] * 6
    flags = 0
    if mode == "standard":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump"); T("_EmissionMap", "tEmis")
        T("_MetallicGlossMap", "tMetal"); T("_DetailAlbedoMap", "tX1")
        flags |= 1 if ("_VERTEXCOLORALBEDO" in kw or f("_VertexColorAlbedo") > 0.5) else 0
        flags |= 2 if "_VERTEXOCCLUSION" in kw else 0
        flags |= 4 if ("_NORMALMAP" in kw and "_BumpMap" in tx) else 0
        flags |= 8 if ("_METALLICGLOSSMAP" in kw and "_MetallicGlossMap" in tx) else 0
        flags |= 16 if "_EMISSION" in kw else 0
        flags |= 32 if "_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A" in kw else 0
        flags |= 64 if ("_DETAIL_MULX2" in kw and "_DetailAlbedoMap" in tx) else 0
        C = [c("_Color"), c("_EmissionColor", (0, 0, 0, 1)), [1, 1, 1, 1], [1, 1, 1, 1]]
        P = [[f("_BumpScale", 1), f("_Metallic"), f("_Glossiness", 0.5), f("_GlossMapScale", 1)]] + [[0, 0, 0, 0]] * 5
    elif mode == "vcblend":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump")
        for i, (a, b) in enumerate((("tO1", "tB1"), ("tO2", "tB2"), ("tO3", "tB3")), 1):
            T(f"_Overlay{i}Tex", a); T(f"_Overlay{i}Bump", b)
        if "_Overlay3Tex" in tx: flags |= 128
        flags |= 2 if "_VERTEXOCCLUSION" in kw else 0
        C = [c("_Color"), c("_Overlay1Color"), c("_Overlay2Color"), c("_Overlay3Color")]
        P = [[f("_Overlay1Blend", .5), f("_Overlay2Blend", .5), f("_Overlay3Blend", .5), 0],
             [f("_Glossiness", .5), f("_Overlay1Glossiness", .5), f("_Overlay2Glossiness", .5), f("_Overlay3Glossiness", .5)],
             [f("_BumpScale", 1), f("_Overlay1BumpScale", 1), f("_Overlay2BumpScale", 1), f("_Overlay3BumpScale", 1)]] + [[0, 0, 0, 0]] * 3
    elif mode == "thsurface":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump"); T("_Overlay2DetailAlbedo", "tX1")
        for i, (a, b) in enumerate((("tO1", "tB1"), ("tO2", "tB2"), ("tO3", "tB3")), 1):
            T(f"_Overlay{i}Tex", a); T(f"_Overlay{i}Bump", b)
        C = [c("_Color"), c("_Overlay1Color"), c("_Overlay2Color"), c("_Overlay3Color")]
        P = [[f("_Overlay1Blend", .5), f("_Overlay2Blend", .5), f("_Overlay3Blend", .5), 0],
             [f("_Glossiness", .5), f("_Overlay1Glossiness", .5), f("_Overlay2Glossiness", .5), f("_Overlay3Glossiness", .5)],
             [f("_BumpScale", 1), f("_Overlay1BumpScale", 1), f("_Overlay2BumpScale", 1), f("_Overlay3BumpScale", 1)]] + [[0, 0, 0, 0]] * 3
    elif mode == "geode":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump"); T("_SurfaceAlbedoTex", "tO1")
        T("_SurfaceBumpMap", "tB1"); T("_CrystalBumpMap", "tB2")
        C = [c("_Color"), c("_SurfaceColor"), c("_CrystalSpecular"), [1, 1, 1, 1]]
        P = [[f("_SurfaceBlend", .5), f("_CrystalBlend", .5), 0, 0],
             [f("_Glossiness", .5), f("_SurfaceGlossiness", .5), f("_CrystalGlossiness", .5), 0],
             [f("_BumpScale", 1), f("_SurfaceBumpScale", 1), f("_CrystalBumpScale", 1), 0]] + [[0, 0, 0, 0]] * 3
    elif mode == "clouds":
        T("_MainTex", "tMain"); T("_BaseHeightTex", "tO1"); T("_RampTex", "tO2")
        T("_OverlayHeightTex", "tO3"); T("_CapTex", "tX1"); T("_CapBump", "tX2")
        C = [c("_Color")] + [[1, 1, 1, 1]] * 3
        P = [c("_CapParams", (1, 0, 0, 0)),
             [f("_TransThickness", .5), f("_TransAmbient"), f("_TransPower", 1), f("_TransDistortion")]] + [[0, 0, 0, 0]] * 4
    elif mode == "cloudwall":
        # Outer Wilds/Environment/Eye of the Universe/Cloud Wall (passe DEFERRED du jeu)
        T("_HeightmapMain", "tO1"); T("_ColorRamp", "tO2"); T("_HeightmapMicro", "tO3")
        C = [c("_Color")] + [[1, 1, 1, 1]] * 3
        P = [c("_WaveScaleMain", (1, 1, .1, 1)), c("_WaveMovementMain", (0, 1, 1, 1)),
             c("_WaveScaleMicro", (10, 1, .1, 1)), c("_WaveMovementMicro", (0, 1, 1, 1)),
             list(EYE_LIGHT_POS) + [EYE_FADE[0]], list(EYE_LIGHT_COL) + [EYE_FADE[1]]]
        C[1] = list(EYE_AMBIENT) + [EYE_LIGHT_RANGE]
    elif mode == "lava":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump"); T("_DataMap", "tO1")
        C = [c("_Color"), c("_EmissionColor", (0, 0, 0, 1)), [1, 1, 1, 1], [1, 1, 1, 1]]
        P = [[f("_BumpScale", 1), f("_HeightScale", 150), f("_FlowDepthFalloff", 30), f("_FlowScale", 1)],
             [f("_FlowSpeed", 1), f("_TexHeight", 15), f("_EdgeFade", 15), f("_TexGlow", .5)],
             [f("_Glossiness", .5), 0, 0, 0]] + [[0, 0, 0, 0]] * 3
    elif mode == "comet":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump"); T("_SnowAlbedoTex", "tO1")
        T("_IceBumpMap", "tB1"); T("_SnowBumpMap", "tB2")
        C = [c("_Color"), c("_SnowColor"), c("_SpecColor"), [1, 1, 1, 1]]
        P = [[f("_Blend", .5), f("_SnowBlend", .5), 0, 0],
             [f("_Glossiness", .5), f("_IceGlossiness", .5), f("_SnowGlossiness", .5), 0],
             [f("_BumpScale", 1), f("_IceBumpScale", 1), f("_SnowBumpScale", 1), 0]] + [[0, 0, 0, 0]] * 3
    elif mode == "glacier":
        T("_MainTex", "tMain"); T("_BumpMap", "tBump"); T("_MetallicGlossMap", "tMetal")
        T("_OverlayMainTex", "tO1"); T("_OverlayBumpMap", "tB1"); T("_OverlayMetallicGlossMap", "tX1")
        if "_MetallicGlossMap" in tx: flags |= 8
        C = [c("_Color"), c("_OverlayColor"), [1, 1, 1, 1], [1, 1, 1, 1]]
        P = [[f("_AngleCutoff", .5), f("_AngleBlendWidth", .1), f("_HeightBlendWidth", .5), 0],
             [f("_BumpScale", 1), f("_OverlayBumpScale", 1), f("_Glossiness", .5), f("_OverlayGlossiness", .5)]] + [[0, 0, 0, 0]] * 4
    elif mode == "sandcolumn":
        T("_MainTex", "tMain")
        C = [c("_Color")] + [[1, 1, 1, 1]] * 3
        P = [[f("_Glossiness", .3), 0, 0, 0]] + [[0, 0, 0, 0]] * 5
    elif mode == "unlit":
        C = [c("_Color")] + [[1, 1, 1, 1]] * 3
    return {"mode": MODES[mode], "mode_name": mode, "flags": flags, "tex": tex, "C": C, "P": P}


# --- Réglages « vus de loin » que le jeu applique à l'exécution (ProxyPlanet.UpdateScale,
# SunProxyEffectController) : valeur = Lerp(min, max, courbe(InverseLerp(dMin, dMax, distance))).
# Valeurs lues dans les prefabs *_DistantProxy (sharedassets1). Les DistantProxy ne
# s'affichent qu'au-delà de 42 km ; on se place juste après (PROXY_VIEW_DIST).
#   _mieCurve : clé (0.0011 ; 1, pente -887.9) -> (1 ; 0) : le Mie tombe à 0 dès ~45,8 km ;
#   _fogCurve / _rayleighCurve : clé (0 ; 1, pente -3.096) -> (1 ; 0, pente -0.06).
PROXY_VIEW_DIST = 50000.0
_MIE_CURVE = ((0.0011, 1.0, -887.869, -887.869), (1.0, 0.0, 0.001, 0.001))
_FOG_CURVE = ((0.0, 1.0, -3.096, -3.096), (1.0, 0.0, -0.06, -0.06))
PROXY_CURVES = {   # matériau -> (propriété, dMin, dMax, vMin, vMax, courbe)
    "Atmosphere_TH_Day_mat": ("_Km", 45000, 750000, 0, 0.02, _MIE_CURVE),
    "Atmosphere_GD_Day_mat": ("_Km", 45000, 500000, 0, 0.01, _MIE_CURVE),
    "Atmosphere_BH_Day_mat": ("_Km", 45000, 750000, 0, 0.01, _MIE_CURVE),
    "Atmosphere_QM_Day_mat": ("_Km", 45000, 500000, 0, 0.1, _MIE_CURVE),
    "Atmosphere_HGTA_Day_mat": ("_Km", 45000, 750000, 0, 0.0, _MIE_CURVE),
    "Atmosphere_HGTB_Day_mat": ("_Km", 45000, 300000, 0, 0.0, _MIE_CURVE),
    "Atmosphere_Sun_mat": ("_Kr", 45000, 1250000, 0, 0.4, _FOG_CURVE),
    "Fog_TH_mat": ("_Density", 45000, 500000, 0, 0.5, _FOG_CURVE),
    "Fog_GD_mat": ("_Density", 45000, 1250000, 0, 1.0, _FOG_CURVE),
    "Fog_BH_mat": ("_Density", 45000, 750000, 0, 0.04, _FOG_CURVE),
    "Fog_QM_DistantProxy_mat": ("_Density", 45000, 300000, 0, 2.0, _FOG_CURVE),
    "Fog_HGTA_mat": ("_Density", 45000, 300000, 0, 0.3, _FOG_CURVE),
    "Fog_HGTB_mat": ("_Density", 45000, 300000, 0, 0.3, _FOG_CURVE),
}


def _curve(keys, t):
    """AnimationCurve.Evaluate de Unity (Hermite, bornée aux clés extrêmes)."""
    if t <= keys[0][0]: return keys[0][1]
    if t >= keys[-1][0]: return keys[-1][1]
    for (t0, v0, _, o0), (t1, v1, i1, _) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            dt = t1 - t0; s = (t - t0) / dt
            return ((2 * s**3 - 3 * s**2 + 1) * v0 + (s**3 - 2 * s**2 + s) * o0 * dt
                    + (-2 * s**3 + 3 * s**2) * v1 + (s**3 - s**2) * i1 * dt)
    return keys[-1][1]


# Écarts volontaires demandés par nico (29/10/2026) : vue à 50 km, le voile de la
# Lune quantique (densité ~1,9) la rendait presque noire ; à 0,5 elle ressemble
# à la lune vue de près en jeu (grise, côté jour visible).
PROXY_OVERRIDES = {("Fog_QM_DistantProxy_mat", "_Density"): 0.5}


def proxy_value(name, prop, default, dist=PROXY_VIEW_DIST):
    if (name, prop) in PROXY_OVERRIDES: return PROXY_OVERRIDES[(name, prop)]
    c = PROXY_CURVES.get(name)
    if not c or c[0] != prop: return default
    _, d0, d1, v0, v1, keys = c
    t = min(max((dist - d0) / (d1 - d0), 0.0), 1.0)
    k = min(max(_curve(keys, t), 0.0), 1.0)          # Mathf.Lerp borne t à [0, 1]
    return v0 + (v1 - v0) * k


def bind_shell(m):
    """Coquilles : kind, textures (tA, tB), C0, Q0, Q1, blend.

    blend : 'add' = (One, One) ; 'over' = (One, OneMinusSrcAlpha) prémultiplié ;
    l'alpha de destination est TOUJOURS conservé (Zero, One) pour garder le
    drapeau « pixel de maillage » de composite.frag.
    cull : 'front' (on dessine les faces arrière) ou 'none'.
    """
    sh = m.get("shader") or ""
    kind = SHELL_SHADERS.get(sh)
    if kind is None: return None
    tx, cl, fl = m.get("textures", {}), m.get("colors", {}), m.get("floats", {})
    f = lambda k, d=0.0: float(fl.get(k, d))
    c = lambda k, d=(1, 1, 1, 1): list(cl.get(k, d))
    tex, C0, Q0, Q1, blend, cull, ramp = {}, [1, 1, 1, 1], [0] * 4, [0] * 4, "add", "front", 0
    if kind in (0, 1):
        # _Km (et _Kr du Soleil) : valeur réglée par le jeu selon la distance (PROXY_CURVES) ;
        # de loin le Mie vaut 0 (sinon gros anneau à contre-jour, ex. Lune quantique Km=0.1).
        C0 = c("_SkyColor", (0.3, 0.7, 1, 1))
        nm = m.get("name", "")
        Q0 = [f("_InnerRadius", 200), f("_OuterRadius", 250),
              proxy_value(nm, "_Kr", f("_Kr", .166)), proxy_value(nm, "_Km", f("_Km", .01))]
        Q1 = [f("_KmDir", -.85), f("_SunIntensity", 1.43), 0, 0]
    elif kind == 2:
        lut = FOG_LUT.get(m["name"])
        if lut: tex["tA"] = (lut, (1, 1, 0, 0))
        if "_ColorRampTex" in tx:
            tex["tB"] = (tx["_ColorRampTex"]["file"], (1, 1, 0, 0)); ramp = 1
        C0 = c("_Tint")
        Q0 = [f("_Radius", 250), proxy_value(m.get("name", ""), "_Density", f("_Density", 1)),
              f("_DensityExp", 1), f("_CenterHack", .5)]
        blend = "over"
    elif kind == 3:
        if "_MainTex" in tx:
            t = tx["_MainTex"]; tex["tA"] = (t["file"], tuple(t["scale"]) + tuple(t["offset"]))
        C0 = c("_Color")
        Q0 = [f("_AngleFade", 2), f("_GeomFadeDist", 1), 0, 0]
        cull = "none"
    elif kind == 4:
        for p, s in (("_MainTex", "tA"), ("_MaskTex", "tB"), ("_NoiseTex", "tNoise")):
            if p in tx:
                t = tx[p]; tex[s] = (t["file"], tuple(t["scale"]) + tuple(t["offset"]))
        C0 = c("_Color")
        Q0 = [f("_MaskWidth", .3), f("_GeomFadeDist", 1), 0, 0]
        Q1 = [f("_NoiseMagnitude", 1), f("_NoiseSpeed", .1), 0, 0]
        cull = "none"
    return {"kind": kind, "tex": tex, "C0": C0, "Q0": Q0, "Q1": Q1, "hasRamp": ramp, "blend": blend, "cull": cull}
