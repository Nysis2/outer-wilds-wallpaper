"""Côté dev : retrouve, pour chaque fichier d'assets, l'objet du jeu dont il vient et vérifie que le
re-décodage redonne exactement le même contenu. Écrit recette.json (livrée avec l'outil : noms, numéros
d'objets et empreintes seulement, rien du jeu)."""
import UnityPy, json, os, re, time, wave
import numpy as np
from PIL import Image
import ow_extract as X

D = os.path.expanduser("~/.local/share/Steam/steamapps/common/Outer Wilds/OuterWilds_Data/")
P = os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies/")
FILES = ["sharedassets1.assets", "sharedassets0.assets", "sharedassets2.assets", "resources.assets",
         "Resources/unity default resources", "globalgamemanagers.assets", "level1"]
t0 = time.time(); envs = {}
def objs(f):
    if f not in envs:
        e = UnityPy.load(D + f)
        envs[f] = (e, [x for n, x in e.files.items() if os.path.basename(n) == os.path.basename(f)][0].objects)
    return envs[f][1]
recette, rate = [], []
def essai(out, kind, want, cands):
    """cands : (fichier, pid) à essayer."""
    for f, pid in cands:
        o = objs(f).get(pid)
        if o is None or o.type.name != X.TYPES[kind]: continue
        e = dict(out=out, kind=kind, file=f, pid=pid, name=o.peek_name())
        try: h, _ = X.produire(D, e, o)
        except Exception as ex: print("  err", out, f, pid, repr(ex)[:80]); continue
        if h == want: recette.append(dict(e, sha=h)); return True
    rate.append(out); print("RATÉ", out, flush=True); return False
def partout(pid): return [(f, pid) for f in FILES]
def par_nom(typ, nom): return [(f, pid) for f in FILES for pid, o in objs(f).items() if o.type.name == typ and o.peek_name() == nom]

# --- maillages
table = {b["assetBundleName"]: b.get("meshNamesByID") for b in json.load(open(D + "StreamingAssets/StreamingAssetsTable.json"))["assetBundles"]}
bundles = {}
for sub in ("meshes", "extra/sun/meshes"):
    for fn in sorted(os.listdir(P + sub)):
        out = sub + "/" + fn; want = X.sha_arrays(dict(np.load(P + out)))
        if fn.startswith("S_"):
            ok = False
            for b, names in table.items():
                m = re.fullmatch(r"S_(.*)_" + re.escape(X.safe(b)) + r"_(\d+)\.npz", fn)
                if not m or not names or int(m.group(2)) >= len(names): continue
                if b not in bundles: bundles[b] = {p.lower(): o for p, o in UnityPy.load(D + "StreamingAssets/" + b).container.items()}
                cp = names[int(m.group(2))].lower(); o = bundles[b].get(cp)
                if o is None: continue
                e = dict(out=out, kind="mesh", bundle=b, container=cp, name=o.read().m_Name)
                if X.produire(D, e, o)[0] == want: recette.append(dict(e, sha=want)); ok = True; break
            if not ok: rate.append(out); print("RATÉ", out)
        else:
            essai(out, "mesh", want, partout(int(re.fullmatch(r".*_(\d+)_(\d+)\.npz", fn).group(2))))
print("maillages", len(recette), round(time.time() - t0), "s", flush=True)

# --- textures nommées <nom>_<pid>.png
for sub in ("textures", "extra/sun/textures"):
    for fn in sorted(os.listdir(P + sub)):
        if not fn.endswith(".png"): continue
        out = sub + "/" + fn
        essai(out, "tex", X.sha_image(Image.open(P + out)), partout(int(re.fullmatch(r".*_(\d+)\.png", fn).group(1))))
# --- textures sans numéro
for out, f, pid in (("extra/opc/Effects_NOM_ProbeLaunchTrail_d.png", "resources.assets", 744),
                    ("extra/opc/Effects_SPA_Star_d.png", "sharedassets0.assets", 299),
                    ("extra/opc/LOD_Effects_GD_ElectricBarrier_d.png", "sharedassets1.assets", 3207),
                    ("extra/opc/LOD_Effects_GD_SandParticles_d.png", "sharedassets1.assets", 2188),
                    ("extra/sat/Effects_SPA_Star_d.png", "sharedassets0.assets", 299),
                    ("extra/eyes/VFX_Eyes_d.png", "sharedassets0.assets", 338),
                    ("extra/stars/star_sprite.png", "sharedassets0.assets", 299),
                    ("extra/stars/nebula_splatter.png", "sharedassets0.assets", 220)):
    essai(out, "tex", X.sha_image(Image.open(P + out)), [(f, pid)])
# --- brouillards 3D, mipmaps
essai("extra/sun/textures/Fog_SUN_d_8069_zyx_rgba8.npy", "tex3d",
      X.sha_arrays(dict(a=np.load(P + "extra/sun/textures/Fog_SUN_d_8069_zyx_rgba8.npy"))), [("sharedassets1.assets", 8069)])
L = P + "../shaders/fog_lut/"
for mat, pid in (("Fog_BH_mat", 8058), ("Fog_GD_mat", 8064), ("Fog_HGTA_mat", 8065), ("Fog_HGTB_mat", 8066),
                 ("Fog_QM_DistantProxy_mat", 8068), ("Fog_SUN_mat", 8069), ("Fog_TH_mat", 8071)):
    essai(f"../shaders/fog_lut/{mat}.png", "lut", X.sha_image(Image.open(L + mat + ".png")), [("sharedassets1.assets", pid)])
essai("extra/stars/nebula_splatter_mips.npz", "mips_alpha",
      X.sha_arrays(dict(np.load(P + "extra/stars/nebula_splatter_mips.npz"))), [("sharedassets0.assets", 220)])
print("textures faites", len(recette), round(time.time() - t0), "s", flush=True)
# --- sons : candidats par durée, puis comparaison exacte
clips = [(pid, o.read()) for pid, o in objs("sharedassets0.assets").items() if o.type.name == "AudioClip"]
for fn in sorted(os.listdir(P + "extra/audio")):
    w = wave.open(P + "extra/audio/" + fn); pr = tuple(w.getparams()[:3]); fr = w.readframes(w.getnframes())
    c = [("sharedassets0.assets", pid) for pid, c in clips if c.m_Frequency == pr[2] and abs(round(c.m_Length * c.m_Frequency) - w.getnframes()) <= 2]
    ok = False
    for f_, pid in c:          # comparaison exacte du PCM ici (Linux), empreinte du son compressé dans la recette
        cl = objs(f_)[pid].read(); h, pr2, fr2 = X.decode_audio(D, cl)
        if (pr2, fr2) == (pr, fr):
            recette.append(dict(out="extra/audio/" + fn, kind="audio", file=f_, pid=pid, name=cl.m_Name, sha=h)); ok = True; break
    if not ok: rate.append(fn); print("RATÉ", fn)
print("total", len(recette), "ratés", rate, round(time.time() - t0), "s")
json.dump(recette, open("recette.json", "w"), indent=0)
