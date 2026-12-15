#!/usr/bin/env bash
# Joue test_scenarios.py dans un bureau virtuel Wine. Usage : ./essais.sh [VAR=VAL…] [S01 S02…]
# S11 / S12 : ./essais.sh WINEDLLOVERRIDES=msvcp140=n S11 S12
# Rapport : wineprefix/drive_c/essais/sorties/rapport.txt
cd "$(dirname "$0")"
export WINEPREFIX=$PWD/wineprefix WINEDEBUG=-all
while [[ "${1:-}" == *=* ]]; do export "$1"; shift; done
Z="Z:${PWD//\//\\}"
exec "$(cat dl/wine.path)/bin/wine" explorer /desktop=owessais,1280x800 'C:\py312\python.exe' "$Z\\test_scenarios.py" "$Z\\dist-partage\\OuterWildsWallpaper\\OuterWildsWallpaper.exe" 'C:\essais\sorties' "$@" > essais.log 2>&1
