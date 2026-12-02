"""Chargement des modèles « vus de loin » d'Outer Wilds exportés par export_proxies.py.

Chaque astre devient une liste d'éléments à dessiner : (fichier npz, sous-maillage,
matériau, matrice locale par rapport au centre de l'astre). Coordonnées Unity
(main gauche, Y en haut), unités = mètres du jeu.
"""
import json, os
import numpy as np

ASSETS = os.environ.get("OW_ASSETS", os.path.expanduser("~/Documents/dev/outer-wilds-assets/proxies"))

def trs(pos, rot, scale):
    x, y, z, w = rot
    R = np.array([
        [1 - 2*(y*y + z*z), 2*(x*y - z*w),     2*(x*z + y*w)],
        [2*(x*y + z*w),     1 - 2*(x*x + z*z), 2*(y*z - x*w)],
        [2*(x*z - y*w),     2*(y*z + x*w),     1 - 2*(x*x + y*y)]], np.float64)
    M = np.eye(4)
    M[:3, :3] = R * np.array(scale)[None, :]
    M[:3, 3] = pos
    return M

EYE_ROOT = "SolarSystemRoot/EyeOfTheUniverse_Body/Sector_EyeOfTheUniverse/SixthPlanet_Root"

# Nom de l'astre -> racines exportées (prefabs DistantProxy ou sous-arbres de la scène)
BODIES = {
    "sun": [("prefab", "Sun_Proxy_Body")],
    "ash": [("prefab", "AshTwin_DistantProxy")],
    "ember": [("prefab", "EmberTwin_DistantProxy")],
    "th": [("prefab", "TimberHearth_DistantProxy")],
    "attlerock": [("prefab", "Terrain_THM_Proxy_Body")],
    "bh": [("prefab", "BrittleHollow_DistantProxy")],
    "lantern": [("scene", "SolarSystemRoot/VolcanicMoon_Pivot/VolcanicMoon_Body/Sector_VM/Proxy_VM"),
                ("scene", "SolarSystemRoot/VolcanicMoon_Pivot/VolcanicMoon_Body/MoltenCore_VM/MoltenCore_Proxy")],
    "gd": [("prefab", "GiantsDeep_DistantProxy")],
    "opc": [("scene", "SolarSystemRoot/OrbitalProbeCannon_Pivot/OrbitalProbeCannon_Body/Sector_OrbitalProbeCannon/Proxy_OrbitalProbeCannon"),
            ("scene", "SolarSystemRoot/OrbitalProbeCannon_Pivot/OrbitalProbeCannon_Body/Sector_OrbitalProbeCannon/Sector_Module_Intact/Proxy_Module_Intact")],
    "db": [("prefab", "DarkBramble_DistantProxy")],
    "comet": [("prefab", "Comet_DistantProxy")],
    "qm": [("prefab", "QuantumMoon_DistantProxy")],
    "wh": [("prefab", "WhiteHole_DistantProxy"),
           ("scene", "SolarSystemRoot/WhiteHole_Body/WhiteHoleVisuals/Singularity")],
    "whs": [("scene", "SolarSystemRoot/WhiteHole_Body/WhiteholeStation_Body/Sector_WhiteholeStation/Proxy_WhiteholeStation"),
            ("scene", "SolarSystemRoot/WhiteHole_Body/WhiteholeStationSuperstructure_Body/Proxy_WhiteholeStationSuperstructure")],
    "sunstation": [("scene", "SolarSystemRoot/SunStation_Pivot/SunStation_Body/Sector_SunStation/Proxy_SunStation")],
    # extension « Echoes of the Eye »
    "stranger": [("scene", "SolarSystemRoot/RingWorld_Body/Sector_RingWorld/Proxy_RingWorld")],
    # coque extérieure fixe (elle ne tourne pas) et vraies voiles solaires, animées (SailOpening)
    "ring": [("scene", "SolarSystemRoot/StaticRing_Body/Proxy_StaticRing"),
             ("scene", "SolarSystemRoot/StaticRing_Body/Geometry_StaticRing/Structure_IP_Station_Static_Outside/SolarSailArms")],
    # Vaisseau hearthien (Ship_Body) : parties extérieures seulement (sim.ship : vol de planète en planète)
    "ship": [("scene", "SolarSystemRoot/TimberHearth_Body/ShipContainer/Ship_Body/" + _p) for _p in (
        "Module_Cockpit/Geo_Cockpit/Cockpit_Geometry/Cockpit_Exterior",
        "Module_Cockpit/Geo_Cockpit/Cockpit_Tech/Cockpit_Tech_Exterior",
        "Module_Cabin/Geo_Cabin/Cabin_Geometry/Cabin_Exterior",
        "Module_Cabin/Geo_Cabin/Cabin_Tech/Cabin_Tech_Exterior",
        "Module_Engine/Geo_Engine/Engine_Geometry/Engine_Exterior",
        "Module_Supplies/Geo_Supplies/Supplies_Geometry/Supplies_Exterior",
        "Module_LandingGear/LandingGear_Right/Geo_LandingGear_Right/LandingGear_RightLeg",
        "Module_LandingGear/LandingGear_Right/Geo_LandingGear_Right/LandingGear_RightFoot",
        "Module_LandingGear/LandingGear_Left/Geo_LandingGear_Left/LandingGear_LeftLeg",
        "Module_LandingGear/LandingGear_Left/Geo_LandingGear_Left/LandingGear_LeftFoot",
        "Module_LandingGear/LandingGear_Front/Geo_LandingGear_Front/LandingGear_FrontLeg",
        "Module_LandingGear/LandingGear_Front/Geo_LandingGear_Front/LandingGear_FrontFoot")] + [
        # flammes des 10 propulseurs (Effects_HEA_ThrusterFlame, longueur pilotée par sim.ship)
        ("scene", "SolarSystemRoot/TimberHearth_Body/ShipContainer/Ship_Body/Module_" + _m + "/Effects_" + _m + "/Thrusters/" + _t)
        for _m, _ts in (("Engine", ("ForwardLeftThrust", "BackwardLeftThrust", "UpLeftThrust", "DownLeftThrust", "RightThrust")),
                        ("Supplies", ("ForwardRightThrust", "BackwardRightThrust", "UpRightThrust", "DownRightThrust", "LeftThrust")))
        for _t in _ts],
    "sat": [("scene", "SolarSystemRoot/HearthianMapSatellite_PivotY/HearthianMapSatellite_PivotX/HearthianMapSatellite_Body/Sector_HearthianMapSatellite/Geometry_HearthianMapSatellite/Props_HEA_MapSatellite")],
    # L'Œil de l'univers (scène EyeOfTheUniverse, exporté par export_eye.py dans eye.json) :
    # planète « SixthPlanet » vue de loin (sphère de croûte) + disque de nuages et tourbillon
    "eye": [("eye", EYE_ROOT + "/Proxy_SixthPlanet"),
            ("eye", EYE_ROOT + "/Effects_SixthPlanet/Effects_Eye_CloudLayer")],
}

DEBRIS = {"CannonBarrel_Body": "barrel", "CannonMuzzle_Body": "muzzle"}

# voiles proxy « fermées / ouvertes » remplacées par les vraies voiles animées
SKIP_NODES = ("Proxy_SolarSails_Closed", "Proxy_SolarSails_Open")
# vaisseau : maillages de collision, d'ombre, de dégâts et voyants (jamais vus de l'extérieur)
SHIP_SKIP = ("Collision", "ShadowCaster", "Shadowcaster", "DamageDecal", "Damaged", "DamageIndicator", "Bubbles")

class Item:
    def __init__(self, body, path, mesh, sub, mat, M, anim=None):
        self.body, self.path, self.mesh, self.sub, self.mat, self.M = body, path, mesh, sub, mat, M
        self.anim = anim       # (matrice du bras, [(chemin relatif, pos, rot, échelle), ...]) pour les voiles

    def at(self, clip, t):
        """Matrice locale à l'instant t (s) du clip d'animation (voiles), sinon M."""
        if self.anim is None or clip is None:
            return self.M
        base, chain = self.anim
        i = min(max(t / clip["dt"], 0.0), clip["n"] - 1.0)
        i0 = int(i); i1 = min(i0 + 1, clip["n"] - 1); f = i - i0
        M = base
        for rel, pos, rot, scl in chain:
            def get(kind, dflt):
                v = clip[kind].get(rel)
                if v is None: return dflt
                return [(1 - f) * a + f * b for a, b in zip(v[i0], v[i1])]
            q = np.array(get("rot", rot)); q = q / np.linalg.norm(q)
            M = M @ trs(get("pos", pos), q, get("scale", scl))
        return M
    def __repr__(self):
        return f"<{self.body} {self.path} sub{self.sub} {self.mat and self.mat['name']}>"

def load_items(include_inactive=False):
    pre = json.load(open(os.path.join(ASSETS, "proxies.json")))
    sce = json.load(open(os.path.join(ASSETS, "scene_proxies.json")))
    try:
        eye = json.load(open(os.path.join(ASSETS, "eye.json")))
    except OSError:
        eye = {}                  # pas encore exporté : pas d'Œil
    items = []
    def walk(n, M, body, path, active, scene=False, chain=None):
        if n["name"] in SKIP_NODES: return
        if body == "ship" and any(k in n["name"] for k in SHIP_SKIP): return
        L = trs(n.get("pos", [0, 0, 0]), n.get("rot", [0, 0, 0, 1]), n.get("scale", [1, 1, 1]))
        W = M @ L
        act = active and n.get("active", True)
        p = path + "/" + n["name"]
        if body == "ring" and n["name"].startswith("Sails_"):
            chain = (W, [], "")
        elif chain is not None:
            rel = (chain[2] + "/" if chain[2] else "") + n["name"]
            chain = (chain[0], chain[1] + [(rel, n.get("pos", [0, 0, 0]), n.get("rot", [0, 0, 0, 1]), n.get("scale", [1, 1, 1]))], rel)
        # Débris du canon (morceaux de canon du lance-sondes) : astres à part dans le jeu
        if body == "gd" and n["name"] in DEBRIS:
            # rendu forcé : dans le proxy lointain de Léviathe, le jeu désactive le
            # MeshRenderer de OPC_Cannon_Tip_Proxy ; sans lui, la bouche du canon
            # (fausse pièce et vrai débris) n'était jamais dessinée (02/11/2026)
            for c in n["children"]:
                walk(c, np.eye(4), DEBRIS[n["name"]], "/" + n["name"], act, True)
            return
        if n.get("mesh") and (act or include_inactive) and (scene or n.get("renderer_enabled", True)):
            for i, m in enumerate(n.get("materials") or [None]):
                items.append(Item(body, p, n["mesh"], i, m, W, (chain[0], chain[1]) if chain else None))
        for c in n["children"]:
            walk(c, W, body, p, act, scene, chain)
    try:
        binfo = json.load(open(os.path.join(ASSETS, "bodies.json")))
    except OSError:
        binfo = {"bodies": {}, "scene_roots": {}}
    def body_world(k):
        b = binfo["bodies"].get(k)
        M = np.eye(4)
        if b: M[:3, :3] = b["rot"]; M[:3, 3] = b["pos"]
        return M
    for body, roots in BODIES.items():
        for kind, name in roots:
            start = np.eye(4)
            if kind == "eye":             # repère de SixthPlanet_Root (sa rotation : sim.EYE_ROT)
                if name not in eye: continue
                # rendu forcé : le jeu n'allume la sphère du proxy (ProxyPlanet) que de loin
                walk(eye[name]["node"], start, body, "", True, True)
                continue
            if kind == "prefab":
                n = dict(pre[name]); n["pos"], n["rot"], n["scale"] = [0, 0, 0], [0, 0, 0, 1], [1, 1, 1]
            else:
                n = sce[name]["node"]
                r = binfo["scene_roots"].get(name)
                if r:   # parents du nœud dans la scène, ramenés au repère de l'astre
                    start = np.linalg.inv(body_world(body)) @ body_world(r["body"]) @ np.array(r["parent_to_body"])
            walk(n, start, body, "", True, kind == "scene")
    return items

def sail_clip():
    try:
        return json.load(open(os.path.join(ASSETS, "sail_anim.json")))
    except OSError:
        return None

_cache = {}
def mesh_arrays(mesh):
    if mesh not in _cache:
        a = dict(np.load(os.path.join(ASSETS, mesh)))
        # Certaines couleurs de sommets sont exportées en octets (0..255) : on ramène à 0..1
        col = a.get("col")
        if col is not None and (col.dtype == np.uint8 or col.max() > 1.5):
            a["col"] = col.astype("f4") / 255.0
        _cache[mesh] = a
    return _cache[mesh]

if __name__ == "__main__":
    import collections
    it = load_items()
    c = collections.Counter(i.body for i in it)
    print(c)
