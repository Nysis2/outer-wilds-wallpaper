#!/usr/bin/env bash
# Fabrique dist-partage/OuterWildsWallpaper (exe + moteur + outil d'extraction, SANS fichiers du jeu) et le zip, sous Wine.
# Les assets sont refaits chez la personne depuis sa copie du jeu (extraction/ow_extract.py + recette.json).
#   packaging/construire-partage.sh            (VERSION=1.3 pour imposer le numéro, sinon le dernier tag git)
# Prérequis : dl/wine.path (dossier de Wine), Python 3.12 dans le préfixe Wine (C:\py312) avec
#             packaging/requirements-windows.txt, et les données chiffrées dans $ASSETS.
set -euo pipefail
cd "$(dirname "$0")/.."
export WINEPREFIX=$PWD/wineprefix WINEDEBUG=-all
WINE=$(cat dl/wine.path)/bin/wine
ASSETS=${ASSETS:-~/Documents/dev/outer-wilds-assets/proxies}
P=packaging
[ -f $P/outer-wilds.ico ] || "$WINE" 'C:\py312\python.exe' $P/icone.py $P/outer-wilds.ico
rm -rf build dist-partage
"$WINE" 'C:\py312\python.exe' -m PyInstaller --noconfirm --log-level WARN --distpath dist-partage $P/OuterWildsWallpaper.spec
D=dist-partage/OuterWildsWallpaper
cp extraction/recette.json "$D/"
# données chiffrées (positions, orbites, matériaux, catalogue d'étoiles) : pas de modèles, textures ni sons
for f in proxies.json scene_proxies.json eye.json bodies.json sail_anim.json meteor.json bh_fragments.json \
         extra/sun/sun_curves.json extra/sun/surface_materials.json extra/stars/stars.npz; do
  mkdir -p "$D/donnees/$(dirname "$f")" && cp "$ASSETS/$f" "$D/donnees/$f"
done
cp $P/outer-wilds.ico "$D/" && cp $P/LISEZMOI.txt "$D/LISEZMOI.txt"
# numéro de version (Paramètres > Applications, journal)
V=${VERSION:-$(git describe --tags 2>/dev/null | sed 's/^v//')}
printf '{"version": "%s"}\n' "${V:-0}" > "$D/version.json"
# Visual C++ : UnityPy et astc_encoder demandent msvcp140.dll, absent d'un Windows tout neuf.
# numpy en livre déjà une copie (renommée) : on la met aussi sous son vrai nom.
cp "$D"/_internal/numpy.libs/msvcp140-*.dll "$D/_internal/msvcp140.dll"
# licences des bibliothèques livrées dans le zip
SP=wineprefix/drive_c/py312/Lib/site-packages
L="$D/LICENCES-TIERS.txt"
cat $P/LICENCES-TIERS-entete.txt > "$L"
ajoute() { printf '\n\n==================== %s ====================\n\n' "$1" >> "$L"; shift; cat "$@" >> "$L"; }
ajoute "Python 3.12" wineprefix/drive_c/py312/LICENSE.txt
for p in numpy pillow moderngl glcontext unitypy fmod_toolkit pyfmodex texture2ddecoder etcpak astc_encoder_py \
         tpk_ar archspec lz4 brotli attrs fsspec pyinstaller; do
  fs=$(find "$SP" -maxdepth 3 -ipath "*/$p-*dist-info/*" -type f \( -iname 'licen*' -o -iname 'copying*' -o -iname 'notice*' \) | sort)
  [ -n "$fs" ] || { echo "ERREUR : pas de licence trouvée pour $p" >&2; exit 1; }
  ajoute "$p" $fs
done
# garde-fou : aucun fichier du jeu dans le dossier à partager
if find "$D" \( -name '*.wav' -o -name '*.png' -o -path '*/meshes/*' -o -path '*/textures/*' \) | grep -q .; then
  echo "ERREUR : des fichiers du jeu sont dans $D" >&2; find "$D" \( -name '*.wav' -o -name '*.png' \) | head >&2; exit 1
fi
(cd dist-partage && rm -f OuterWildsWallpaper.zip && python3 -m zipfile -c OuterWildsWallpaper.zip OuterWildsWallpaper)
du -sh "$D" dist-partage/OuterWildsWallpaper.zip
