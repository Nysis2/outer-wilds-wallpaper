# PyInstaller (Windows ou Wine), depuis la racine du dépôt : python -m PyInstaller packaging/OuterWildsWallpaper.spec
# Le moteur (src/) + l'outil qui refait les fichiers depuis le jeu de la personne (extraction/).
import glob, os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.dirname(SPECPATH)
SRC, EXTRACTION = os.path.join(ROOT, "src"), os.path.join(ROOT, "extraction")
ICONE = os.path.join(SPECPATH, "outer-wilds.ico")

datas = [(f, ".") for ext in ("frag", "vert", "glsl") for f in glob.glob(os.path.join(SRC, "*." + ext))] + [(ICONE, ".")]
mods = [os.path.basename(f)[:-3] for d in (SRC, EXTRACTION) for f in glob.glob(os.path.join(d, "*.py"))
        if os.path.basename(f) != "faire_recette.py"]
binaries = []
for pkg in ("UnityPy", "fmod_toolkit", "pyfmodex", "archspec", "texture2ddecoder", "etcpak", "astc_encoder", "tpk_ar"):
    try:
        d, b, h = collect_all(pkg); datas += d; binaries += b; mods += h
    except Exception as e:
        print("collect_all", pkg, e)
a = Analysis([os.path.join(SRC, "wallpaper_win.py")], pathex=[SRC, EXTRACTION], datas=datas, binaries=binaries,
             hiddenimports=mods, excludes=["tkinter", "gi", "matplotlib", "scipy", "IPython"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8", None, "OPTION")], exclude_binaries=True, name="OuterWildsWallpaper",
          console=False, icon=ICONE, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="OuterWildsWallpaper", upx=False)
