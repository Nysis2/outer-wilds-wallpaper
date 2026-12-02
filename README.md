# Fond d'écran animé Outer Wilds (Windows 10 / 11)

Le système solaire d'Outer Wilds en fond d'écran : la boucle de 22 minutes, sur tous les écrans,
avec zoom sur les astres à la souris.

**Ce dépôt ne contient aucun fichier du jeu.** Il faut posséder Outer Wilds (Steam ou Epic) :
au premier lancement, le programme lit votre copie du jeu et en tire les modèles, textures et
sons dont il a besoin. Chaque fichier est contrôlé par une empreinte avant d'être utilisé.

## Installer

1. Télécharger `OuterWildsWallpaper.zip` dans les [versions](../../releases).
2. Dézipper, lancer `OuterWildsWallpaper.exe`.
3. Lire `LISEZMOI.txt` pour la souris, l'icône près de l'horloge et la désinstallation.

La version Xbox / Game Pass ne convient pas (fichiers verrouillés).

## Contenu

- `src/` : le moteur (Python + OpenGL) et le lanceur Windows.
- `extraction/` : l'outil qui refait les fichiers depuis le jeu (`ow_extract.py`, `recette.json`,
  `preparation_win.py`).
- `construire-partage.sh` : fabrique le zip sous Wine (PyInstaller).

Projet de fan, sans lien avec Mobius Digital ni Annapurna Interactive. Outer Wilds leur appartient.
