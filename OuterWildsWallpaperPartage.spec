# Version à partager (sans fichiers du jeu) : le moteur + l'outil qui refait les assets depuis le jeu.
import glob, os
from PyInstaller.utils.hooks import collect_all
SRC = "src"
datas = [(f, ".") for f in glob.glob(os.path.join(SRC, "*.frag")) + glob.glob(os.path.join(SRC, "*.vert"))
         + glob.glob(os.path.join(SRC, "*.glsl"))] + [("outer-wilds.ico", ".")]
mods = [os.path.basename(f)[:-3] for f in glob.glob(os.path.join(SRC, "*.py"))]
binaries = []
for pkg in ("UnityPy", "fmod_toolkit", "pyfmodex", "archspec", "texture2ddecoder", "etcpak", "astc_encoder", "tpk_ar"):
    try:
        d, b, h = collect_all(pkg); datas += d; binaries += b; mods += h
    except Exception as e: print("collect_all", pkg, e)
a = Analysis([os.path.join(SRC, "wallpaper_win.py")], pathex=[SRC], datas=datas, binaries=binaries, hiddenimports=mods,
             excludes=["tkinter", "gi", "matplotlib", "scipy", "IPython"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8", None, "OPTION")], exclude_binaries=True, name="OuterWildsWallpaper",
          console=False, icon="outer-wilds.ico", upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="OuterWildsWallpaper", upx=False)
