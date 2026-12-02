"""Sol des astres pour les atterrissages du vaisseau (sim._ship_sim) : lancer de rayon
sur les vrais maillages du jeu, dans le repère de l'astre. Seules les surfaces solides
comptent (pas d'atmosphère, de brouillard, de nuages, de flammes, de colonne de sable)."""
import numpy as np
import owscene

_SKIP = ("Atmosphere", "Fog", "Cloud", "Flame", "Sand Column", "Lava Sphere", "Unlit")
_ITEMS = None
_TRIS = {}


def _tris(body):
    global _ITEMS
    if body not in _TRIS:
        if _ITEMS is None:
            _ITEMS = owscene.load_items()
        out = []
        for it in _ITEMS:
            if it.body != body:
                continue
            sh = (it.mat or {}).get("shader") or ""
            if any(k in sh for k in _SKIP):
                continue
            a = owscene.mesh_arrays(it.mesh)
            idx = a.get(f"idx{it.sub}")
            if idx is None:
                continue
            P = (it.M[:3, :3] @ a["pos"][:, :3].T).T + it.M[:3, 3]
            out.append(P[idx.reshape(-1, 3)])
        _TRIS[body] = np.concatenate(out).astype(np.float64) if out else np.zeros((0, 3, 3))
    return _TRIS[body]


def ray(body, o, d):
    """Premier point touché par le rayon o + t·d (t > 0, repère de l'astre), ou None."""
    T = _tris(body)
    if not len(T):
        return None
    d = np.asarray(d, float) / np.linalg.norm(d)
    v0, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-9
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = o - v0
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    v = (q @ d) * inv
    t = (e2 * q).sum(1) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
    if not hit.any():
        return None
    return o + d * float(t[hit].min())


def surface(body, direction, r_out=2000.0):
    """Point du sol dans une direction (depuis le centre), vu de l'extérieur, ou None."""
    n = np.asarray(direction, float) / np.linalg.norm(direction)
    return ray(body, n * r_out, -n)
