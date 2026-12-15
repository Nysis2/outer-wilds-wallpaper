#!/usr/bin/env bash
# Joue tests/test_scenarios.py dans un bureau virtuel Wine, sur dist-partage (packaging/construire-partage.sh).
# Usage : tests/essais.sh [VAR=VAL…] [S01 S02…]
# S11 / S12 : tests/essais.sh WINEDLLOVERRIDES=msvcp140=n S11 S12
# Rapport : wineprefix/drive_c/essais/sorties/rapport.txt
cd "$(dirname "$0")/.."
export WINEPREFIX=$PWD/wineprefix WINEDEBUG=-all
while [[ "${1:-}" == *=* ]]; do export "$1"; shift; done
Z="Z:${PWD//\//\\}"
exec "$(cat dl/wine.path)/bin/wine" explorer /desktop=owessais,1280x800 'C:\py312\python.exe' "$Z\\tests\\test_scenarios.py" "$Z\\dist-partage\\OuterWildsWallpaper\\OuterWildsWallpaper.exe" 'C:\essais\sorties' "$@" > essais.log 2>&1
