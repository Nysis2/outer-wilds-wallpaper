"""Fabrique le dossier « assets » du fond d'écran à partir de la copie du jeu de la personne.

Rien du jeu n'est livré : chaque fichier est relu dans OuterWilds_Data, décodé, puis comparé à une
empreinte SHA-256 du contenu décodé (sommets, pixels, PCM) avant d'être écrit.
Sert aussi côté dev (faire_recette.py) : mêmes fonctions de décodage des deux côtés."""
import hashlib, io, json, os, wave
import numpy as np


def safe(n):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in n)


def sha_arrays(arr):
    h = hashlib.sha256()
    for k in sorted(arr):
        a = np.ascontiguousarray(arr[k])
        h.update(k.encode()); h.update(str(a.dtype).encode()); h.update(str(a.shape).encode()); h.update(a.tobytes())
    return h.hexdigest()


def sha_image(im):
    h = hashlib.sha256()
    h.update(im.mode.encode()); h.update(str(im.size).encode()); h.update(im.tobytes())
    return h.hexdigest()


def sha_pcm(params, frames):
    h = hashlib.sha256()
    h.update(repr(tuple(params)).encode()); h.update(frames)
    return h.hexdigest()


def decode_mesh(me):
    from UnityPy.helpers.MeshHelper import MeshHandler
    h = MeshHandler(me); h.process()
    vc = h.m_VertexCount

    def grab(v, c):
        a = np.asarray(v, np.float32).reshape(-1)
        d = a.size // vc
        return a[: vc * d].reshape(vc, d)[:, :c]
    arr = dict(pos=grab(h.m_Vertices, 3))
    for k, n, c in (("nrm", "m_Normals", 3), ("uv0", "m_UV0", 2), ("uv1", "m_UV1", 2), ("col", "m_Colors", 4), ("tan", "m_Tangents", 4)):
        v = getattr(h, n, None)
        if v is not None and len(v): arr[k] = grab(v, c)
    for i, sm in enumerate(h.get_triangles()):
        arr[f"idx{i}"] = np.asarray(sm, np.uint32).reshape(-1)
    b = me.m_LocalAABB
    arr["aabb"] = np.array([b.m_Center.x, b.m_Center.y, b.m_Center.z, b.m_Extent.x, b.m_Extent.y, b.m_Extent.z], np.float32)
    return arr


def _brut(data_dir, source, offset, size):
    """Lit un morceau de .resS / .resource directement (UnityPy confond parfois les deux fichiers)."""
    with open(os.path.join(data_dir, os.path.basename(source)), "rb") as f:
        f.seek(offset); return f.read(size)


def pixels_bruts(data_dir, t):
    d = bytes(t.image_data) if getattr(t, "image_data", None) else b""
    if not d:
        sd = t.m_StreamData; d = _brut(data_dir, sd.path, sd.offset, sd.size)
    return d


def decode_tex3d(data_dir, t):
    d = pixels_bruts(data_dir, t)
    if len(d) != t.m_Width * t.m_Height * t.m_Depth * 4: raise ValueError("format de texture 3D inattendu")
    return np.frombuffer(d, np.uint8).reshape(t.m_Depth, t.m_Height, t.m_Width, 4)


def decode_mips_alpha(data_dir, t):
    if int(t.m_TextureFormat) != 4: raise ValueError("format de texture inattendu")
    d = pixels_bruts(data_dir, t); out, off, w, h = {}, 0, t.m_Width, t.m_Height
    for k in range(t.m_MipCount):
        out[f"mip{k}"] = np.frombuffer(d, np.uint8, w * h * 4, off).reshape(h, w, 4)[..., 3].copy()
        off += w * h * 4; w, h = max(1, w // 2), max(1, h // 2)
    return out


def decode_audio(data_dir, c):
    """-> (empreinte du son compressé du jeu, paramètres, PCM). L'empreinte porte sur les octets du jeu :
    le PCM décodé varie d'un cran (arrondi) entre Linux et Windows."""
    import fmod_toolkit
    r = c.m_Resource
    d = bytes(c.m_AudioData) if c.m_AudioData else _brut(data_dir, r.m_Source, r.m_Offset, r.m_Size)
    s = fmod_toolkit.raw_to_wav(d, "clip", c.m_Channels or 2, c.m_Frequency or 44100)
    w = wave.open(io.BytesIO(next(iter(s.values()))))
    return hashlib.sha256(d).hexdigest(), tuple(w.getparams()[:3]), w.readframes(w.getnframes())


TYPES = dict(mesh="Mesh", tex="Texture2D", mips_alpha="Texture2D", tex3d="Texture3D", lut="Texture3D", audio="AudioClip")


def produire(data_dir, e, obj):
    """Décode l'objet du jeu pour l'entrée de recette e -> (empreinte, fonction d'écriture(chemin))."""
    k = e["kind"]; x = obj.read()
    if k == "mesh":
        a = decode_mesh(x); return sha_arrays(a), lambda p: np.savez_compressed(p, **a)
    if k == "tex":
        im = x.image; return sha_image(im), lambda p: im.save(p)
    if k == "mips_alpha":
        a = decode_mips_alpha(data_dir, x); return sha_arrays(a), lambda p: np.savez_compressed(p, **a)
    if k == "tex3d":
        a = decode_tex3d(data_dir, x); return sha_arrays(dict(a=a)), lambda p: np.save(p, a)
    if k == "lut":       # tranche v=1 du brouillard, retournée
        from PIL import Image
        im = Image.fromarray(np.ascontiguousarray(decode_tex3d(data_dir, x)[:, -1][::-1]), "RGBA")
        return sha_image(im), lambda p: im.save(p)
    if k == "audio":
        h, pr, fr = decode_audio(data_dir, x)

        def ecrire(p):
            with wave.open(p, "wb") as w:
                w.setnchannels(pr[0]); w.setsampwidth(pr[1]); w.setframerate(pr[2]); w.writeframes(fr)
        return h, ecrire
    raise ValueError(k)


class Jeu:
    """Fichiers du jeu ouverts à la demande (un seul gros fichier en mémoire à la fois)."""
    def __init__(self, data_dir):
        self.d = data_dir; self.nom = None; self.objs = None; self.index = None

    def ouvrir(self, src):
        if src == self.nom: return
        import UnityPy
        self.objs = self.index = None; self.nom = src
        if src.startswith("bundle:"):
            e = UnityPy.load(os.path.join(self.d, "StreamingAssets", *src[7:].split("/")))
            self.objs = {p.lower(): o for p, o in e.container.items()}
        else:
            e = UnityPy.load(os.path.join(self.d, *src.split("/")))
            base = os.path.basename(src)
            self.objs = [x for n, x in e.files.items() if os.path.basename(n) == base][0].objects
        self._env = e

    def candidats(self, e):
        """L'objet attendu d'abord ; sinon (autre version du jeu) tous ceux du même nom et du même type."""
        typ = TYPES[e["kind"]]
        if "bundle" in e:
            o = self.objs.get(e["container"])
            if o is not None: yield o
            return
        o = self.objs.get(e["pid"])
        if o is not None and o.type.name == typ: yield o
        if self.index is None:
            self.index = {}
            for pid, x in self.objs.items():
                if x.type.name in TYPES.values():
                    try: self.index.setdefault((x.type.name, x.peek_name()), []).append(x)
                    except Exception: pass
        for x in self.index.get((typ, e["name"]), []):
            if x is not o: yield x


def source(e):
    return "bundle:" + e["bundle"] if "bundle" in e else e["file"]


def extraire(data_dir, out_dir, recette, progres=None, verifier_seulement=False):
    """Écrit tous les fichiers de la recette. Retourne la liste des fichiers impossibles à refaire
    (source absente, contenu différent). progres(fait, total, texte)."""
    jeu = Jeu(data_dir); rates = []
    ordre = sorted(recette, key=lambda e: (source(e), e["out"]))
    for i, e in enumerate(ordre):
        if progres: progres(i, len(ordre), e["out"])
        dest = os.path.join(out_dir, *e["out"].split("/")); ok = False; pb = ""
        try:
            jeu.ouvrir(source(e))
            for o in jeu.candidats(e):
                try: h, ecrire = produire(data_dir, e, o)
                except Exception as ex: pb = repr(ex); continue
                if h == e["sha"]:
                    if not verifier_seulement:
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        tmp = dest + ".tmp" + os.path.splitext(dest)[1]
                        ecrire(tmp); os.replace(tmp, dest)
                    ok = True; break
        except Exception as ex:
            ok = False; e = dict(e, erreur=repr(ex))
        if not ok: rates.append(e if "erreur" in e or not pb else dict(e, erreur=pb))
    if progres: progres(len(ordre), len(ordre), "")
    return rates
