#!/usr/bin/env bash
# Fabrique dist-partage/OuterWildsWallpaper (exe + moteur + outil d'extraction, SANS fichiers du jeu) et le zip.
# Les assets sont refaits chez la personne depuis sa copie du jeu (extraction/ow_extract.py + recette.json).
set -euo pipefail
cd "$(dirname "$0")"
export WINEPREFIX=$PWD/wineprefix WINEDEBUG=-all
WINE=$(cat dl/wine.path)/bin/wine
MOTEUR=~/Documents/dev/outer-wilds-wallpaper
ASSETS=~/Documents/dev/outer-wilds-assets/proxies
rm -rf src build dist-partage && mkdir src
for f in "$MOTEUR"/*.py "$MOTEUR"/*.frag "$MOTEUR"/*.vert "$MOTEUR"/*.glsl; do
  case "$(basename "$f")" in wallpaper.py|test_*|preview.py) continue;; esac
  cp "$f" src/
done
cp extraction/ow_extract.py extraction/preparation_win.py src/
"$WINE" 'C:\py312\python.exe' icone.py outer-wilds.ico
"$WINE" 'C:\py312\python.exe' -m PyInstaller --noconfirm --log-level WARN --distpath dist-partage OuterWildsWallpaperPartage.spec
D=dist-partage/OuterWildsWallpaper
cp extraction/recette.json "$D/"
# données chiffrées (positions, orbites, matériaux, catalogue d'étoiles) : pas de modèles, textures ni sons
for f in proxies.json scene_proxies.json eye.json bodies.json sail_anim.json meteor.json bh_fragments.json \
         extra/sun/sun_curves.json extra/sun/surface_materials.json extra/stars/stars.npz; do
  mkdir -p "$D/donnees/$(dirname "$f")" && cp "$ASSETS/$f" "$D/donnees/$f"
done
cp outer-wilds.ico "$D/" && cp LISEZMOI-partage.txt "$D/LISEZMOI.txt"
# garde-fou : aucun fichier du jeu dans le dossier à partager
if find "$D" \( -name '*.wav' -o -name '*.png' -o -path '*/meshes/*' -o -path '*/textures/*' \) | grep -q .; then
  echo "ERREUR : des fichiers du jeu sont dans $D" >&2; find "$D" \( -name '*.wav' -o -name '*.png' \) | head >&2; exit 1
fi
(cd dist-partage && rm -f OuterWildsWallpaper.zip && python3 -m zipfile -c OuterWildsWallpaper.zip OuterWildsWallpaper)
du -sh "$D" dist-partage/OuterWildsWallpaper.zip
