# PyInstaller : python -m PyInstaller OuterWildsWallpaper.spec  (sous Windows ou Wine)
import glob, os
SRC = "src"
datas = [(f, ".") for f in glob.glob(os.path.join(SRC, "*.frag")) + glob.glob(os.path.join(SRC, "*.vert"))
         + glob.glob(os.path.join(SRC, "*.glsl"))] + [("outer-wilds.ico", ".")]
mods = [os.path.basename(f)[:-3] for f in glob.glob(os.path.join(SRC, "*.py"))]
a = Analysis([os.path.join(SRC, "wallpaper_win.py")], pathex=[SRC], datas=datas, hiddenimports=mods,
             excludes=["tkinter", "gi", "matplotlib", "scipy", "IPython"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8", None, "OPTION")], exclude_binaries=True, name="OuterWildsWallpaper",
          console=False, icon="outer-wilds.ico", upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="OuterWildsWallpaper", upx=False)
