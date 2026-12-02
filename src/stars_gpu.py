"""Prépare le ciel étoilé d'Outer Wilds pour composite.frag (voir specs/starfield.md).

    import stars_gpu
    sky = stars_gpu.build(total_w=5120, h=1440)          # tableaux numpy
    tex = stars_gpu.upload(ctx, sky)                      # textures moderngl
    stars_gpu.bind(prog, tex, sky, first_unit=2)          # textures + uniformes

Projection « fenêtre sur le ciel » : la direction de vue D (celle de la caméra
orthographique) est au centre du panorama ; azimut et hauteur sont linéaires en
pixels (projection cylindrique équidistante), même nombre de px par radian sur
les deux axes. Rien ne bouge : les positions sont calculées une fois pour toutes.
"""
import math, os
import numpy as np

HERE = os.path.join(os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies")), "extra", "stars")
GAME_K = 720.0 / math.tan(math.radians(35.0))   # px/rad du jeu : 1440p, FOV vertical 70° (réglage par défaut)


def srgb_to_linear(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def basis(elev):
    R = np.array([1.0, 0.0, 0.0])
    U = np.array([0.0, math.cos(elev), math.sin(elev)])
    D = np.array([0.0, -math.sin(elev), math.cos(elev)])
    return R, U, D


def project(dirs, total_w, h, elev=0.26, hfov_deg=110.0):
    """Directions (N,3, repère Unity) -> pixels du panorama (gl_FragCoord + panelX), et masque devant."""
    R, U, D = basis(elev)
    x, y, z = dirs @ R, dirs @ U, dirs @ D
    phi = np.arctan2(x, z)
    th = np.arcsin(np.clip(y, -1, 1))
    k = (total_w * 0.5) / math.radians(hfov_deg * 0.5)
    return np.stack([total_w * 0.5 + phi * k, h * 0.5 + th * k], 1), k


def build(total_w=5120, h=1440, elev=0.26, hfov_deg=110.0, size_k=GAME_K, cell=32):
    """size_k : px par radian utilisés pour la TAILLE des sprites (pas leur position).
    GAME_K (≈1028) donne des étoiles et nébuleuses de la même taille en pixels qu'en jeu à 1440p ;
    mettre la valeur 'k' renvoyée (≈2667 pour 5120 px / 110°) pour des tailles angulaires exactes.

    Tout le ciel (360° x 180°) est rangé dans la même projection que la vue d'ensemble :
    le panorama n'en est qu'une fenêtre, et la caméra du zoom (qui tourne autour d'un astre)
    lit le reste (composite.frag : skyPx). Les étoiles proches de la couture (azimut ±180°)
    sont copiées des deux côtés."""
    S = np.load(os.path.join(HERE, "stars.npz"))
    size_k = size_k * h / 1440.0
    pix, k = project(S["dir"].astype(np.float64), total_w, h, elev, hfov_deg)
    hs = 0.05 * S["scale"] / S["dist"] * size_k                    # demi-côté du quad (px)
    col = srgb_to_linear(S["color"])                                # le shader du jeu linéarise la couleur
    marg = 2.2 / 12.0 * size_k                                      # rayon max d'une nébuleuse (px)
    seam = math.pi * k
    x0 = total_w * 0.5 - seam - marg - 40
    y0 = h * 0.5 - 0.5 * math.pi * k - 40
    # copies de part et d'autre de la couture
    base = np.nonzero(S["scale"] > 0)[0]
    dx = pix[:, 0] - total_w * 0.5
    left = base[dx[base] > seam - marg - 40]
    right = base[dx[base] < -seam + marg + 40]
    src = np.concatenate([base, left, right])
    P = pix[src].copy()
    P[len(base):len(base) + len(left), 0] -= 2 * seam
    P[len(base) + len(left):, 0] += 2 * seam
    gw = int(math.ceil((2 * (seam + marg + 40)) / cell)) + 1
    gh = int(math.ceil((math.pi * k + 80) / cell)) + 1
    cx = np.clip(((P[:, 0] - x0) // cell).astype(int), 0, gw - 1)
    cy = np.clip(((P[:, 1] - y0) // cell).astype(int), 0, gh - 1)
    cid = cy * gw + cx
    o = np.argsort(cid, kind="stable"); src, P, cid = src[o], P[o], cid[o]
    n = len(src)
    stars = np.zeros((3, n, 4), np.float32)                         # 3 lignes de n texels RGBA32F
    stars[0] = np.c_[P, hs[src], S["brightness"][src]]
    stars[1] = np.c_[col[src], np.zeros(n)]
    stars[2] = np.c_[S["death_start"][src], S["death_length"][src], S["supernova"][src].astype(np.float32), S["dist"][src]]
    cells = np.zeros((gh, gw, 2), np.float32)                       # (premier indice, nombre)
    start = np.searchsorted(cid, np.arange(gw * gh))
    end = np.searchsorted(cid, np.arange(gw * gh), side="right")
    cells[..., 0] = start.reshape(gh, gw); cells[..., 1] = (end - start).reshape(gh, gw)
    # Supernovas (nébuleuse jusqu'à ~150 px * size_k/1028 autour de l'étoile), copies à la couture comprises
    sm = (S["supernova"] & (S["scale"] > 0))[src]
    si = np.nonzero(sm)[0]; si = si[np.argsort(S["death_end"][src[si]], kind="stable")]
    sn = np.zeros((2, max(len(si), 1), 4), np.float32)
    sn[0, :len(si)] = np.c_[P[si], S["death_end"][src[si]], S["dist"][src[si]]]
    sn[1, :len(si)] = np.c_[S["color"][src[si]], src[si].astype(np.float32)]  # couleur GAMMA (non linéarisée, cf. spec) + graine
    # Grille grossière des supernovas : chaque case liste celles qui la touchent (triées par deathEnd)
    sc = 256
    sgw, sgh = int(math.ceil(gw * cell / sc)), int(math.ceil(gh * cell / sc))
    lists = [[] for _ in range(sgw * sgh)]
    for j in range(len(si)):
        x, y = sn[0, j, 0] - x0, sn[0, j, 1] - y0
        for cy_ in range(max(int((y - marg) // sc), 0), min(int((y + marg) // sc), sgh - 1) + 1):
            for cx_ in range(max(int((x - marg) // sc), 0), min(int((x + marg) // sc), sgw - 1) + 1):
                lists[cy_ * sgw + cx_].append(j)
    flat = [j for l in lists for j in l] or [0]
    sncells = np.zeros((sgh, sgw, 2), np.float32)
    o = 0
    for c, l in enumerate(lists):
        sncells[c // sgw, c % sgw] = (o, len(l)); o += len(l)
    w_idx = 4096
    snidx = np.zeros((int(math.ceil(len(flat) / w_idx)), w_idx, 1), np.float32)
    snidx.reshape(-1)[:len(flat)] = flat
    assert max(n, len(si)) <= 16384
    return dict(stars=stars, cells=cells, sn=sn, n_stars=n, n_sn=len(si), cell=cell, sncells=sncells, snidx=snidx, sncell=sc,
                size_k=size_k, pos_k=k, grid=(gw, gh), origin=(x0, y0), elev=elev)


def upload(ctx, sky):
    """Crée les textures moderngl (RGBA32F/RG32F, NEAREST) + les deux sprites (sRGB, mipmaps)."""
    import moderngl
    from PIL import Image

    def ftex(a):
        hh, ww, c = a.shape
        t = ctx.texture((ww, hh), c, np.ascontiguousarray(a, np.float32).tobytes(), dtype="f4")
        t.filter = (moderngl.NEAREST, moderngl.NEAREST); t.repeat_x = t.repeat_y = False
        return t

    def img(name, comps):
        im = np.asarray(Image.open(os.path.join(HERE, name)).convert("RGBA" if comps == 4 else "RGB"))
        if comps == 4:   # seule la couche alpha de la nébuleuse sert ; RGB = blanc
            pass
        t = ctx.texture((im.shape[1], im.shape[0]), comps, np.ascontiguousarray(im).tobytes(),
                        internal_format=0x8C43 if comps == 4 else 0x8C41)   # GL_SRGB8_ALPHA8 / GL_SRGB8
        t.build_mipmaps(); t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        t.repeat_x = t.repeat_y = False
        return t

    def neb_sprite():
        """Effects_Eye_StarSplatter_d avec la chaîne de mipmaps DU JEU (nebula_splatter_mips.npz, couche alpha).
        Les mips de Unity conservent la couverture de l'alpha : les mouchetures gardent un pic ~0,5–0,8 aux
        petites tailles (les mips 7+ valent 0,5 partout), au lieu de s'effacer comme avec une moyenne simple
        (build_mipmaps). Sans elles, l'érosion du shader efface la nébuleuse tant qu'elle est petite.
        Données en ordre Unity (ligne 0 = bas = v 0), donc pas de retournement."""
        p = os.path.join(HERE, "nebula_splatter_mips.npz")
        if not os.path.exists(p):
            return img("nebula_splatter.png", 4)
        M = np.load(p)
        n = len(M.files)
        t = ctx.texture((1024, 1024), 1, None, dtype="f1")
        t.build_mipmaps(0, n - 1)
        for l in range(n):
            t.write(np.ascontiguousarray(M[f"mip{l}"]).tobytes(), level=l)
        t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)    # mélange entre niveaux : pas de saut de motif
        t.repeat_x = t.repeat_y = False
        t.swizzle = "111R"                                                # .a = alpha du jeu, RGB blanc
        return t

    return dict(starTex=ftex(sky["stars"]), cellTex=ftex(sky["cells"]), snTex=ftex(sky["sn"]),
                snCellTex=ftex(sky["sncells"]), snIdxTex=ftex(sky["snidx"]),
                starSprite=img("star_sprite.png", 3), nebSprite=neb_sprite())


def bind(prog, tex, sky, first_unit=2):
    u = first_unit
    for name in ("starTex", "cellTex", "snTex", "starSprite", "nebSprite", "snCellTex", "snIdxTex"):
        tex[name].use(u)
        if name in prog: prog[name].value = u
        u += 1
    for name, v in (("skyCell", float(sky["cell"])), ("snCell", float(sky["sncell"])), ("nSN", sky["n_sn"]), ("sizeK", float(sky["size_k"])),
                    ("skyOrigin", tuple(map(float, sky["origin"]))), ("skyK", float(sky["pos_k"]))):
        if name in prog: prog[name].value = v
