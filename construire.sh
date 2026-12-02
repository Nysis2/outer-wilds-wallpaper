#!/usr/bin/env bash
# Fabrique dist/OuterWildsWallpaper (exe + moteur + assets) et le zip, sous Wine.
set -euo pipefail
cd "$(dirname "$0")"
export WINEPREFIX=$PWD/wineprefix WINEDEBUG=-all
WINE=$(cat dl/wine.path)/bin/wine
MOTEUR=~/Documents/dev/outer-wilds-wallpaper
ASSETS=~/Documents/dev/outer-wilds-assets/proxies
rm -rf src build dist && mkdir src
for f in "$MOTEUR"/*.py "$MOTEUR"/*.frag "$MOTEUR"/*.vert "$MOTEUR"/*.glsl; do
  case "$(basename "$f")" in wallpaper.py|test_*|preview.py) continue;; esac
  cp "$f" src/
done
"$WINE" 'C:\py312\python.exe' icone.py outer-wilds.ico
"$WINE" 'C:\py312\python.exe' -m PyInstaller --noconfirm --log-level WARN OuterWildsWallpaper.spec
D=dist/OuterWildsWallpaper
cp -r "$ASSETS" "$D/assets"
mkdir -p "$D/shaders" && cp -r "$ASSETS/../shaders/fog_lut" "$D/shaders/"   # lu par render.load_pixels (assets/../shaders)
cp outer-wilds.ico LISEZMOI.txt "$D/"
(cd dist && rm -f OuterWildsWallpaper.zip && python3 -m zipfile -c OuterWildsWallpaper.zip OuterWildsWallpaper)
du -sh "$D" dist/OuterWildsWallpaper.zip
