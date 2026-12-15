#!/usr/bin/env bash
# Version PERSONNELLE : dist/OuterWildsWallpaper avec les assets déjà extraits à côté de l'exe (fichiers du jeu :
# ne jamais la partager ni la publier). Sous Wine, mêmes prérequis que construire-partage.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
export WINEPREFIX=$PWD/wineprefix WINEDEBUG=-all
WINE=$(cat dl/wine.path)/bin/wine
ASSETS=${ASSETS:-~/Documents/dev/outer-wilds-assets/proxies}
P=packaging
[ -f $P/outer-wilds.ico ] || "$WINE" 'C:\py312\python.exe' $P/icone.py $P/outer-wilds.ico
rm -rf build dist
"$WINE" 'C:\py312\python.exe' -m PyInstaller --noconfirm --log-level WARN $P/OuterWildsWallpaper.spec
D=dist/OuterWildsWallpaper
cp -r "$ASSETS" "$D/assets"
mkdir -p "$D/shaders" && cp -r "$ASSETS/../shaders/fog_lut" "$D/shaders/"   # lu par render.load_pixels (assets/../shaders)
cp $P/outer-wilds.ico "$D/" && cp $P/LISEZMOI-perso.txt "$D/LISEZMOI.txt"
(cd dist && rm -f OuterWildsWallpaper.zip && python3 -m zipfile -c OuterWildsWallpaper.zip OuterWildsWallpaper)
du -sh "$D" dist/OuterWildsWallpaper.zip
