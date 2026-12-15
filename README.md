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

La version Xbox / Game Pass n'est pas prise en charge : le programme la reconnaît et le dit clairement.

## Contenu

- `src/` : le moteur (Python + OpenGL) et le lanceur Windows.
- `extraction/` : l'outil qui refait les fichiers depuis le jeu (`ow_extract.py`, `recette.json`,
  `preparation_win.py`).
- `construire-partage.sh` : fabrique le zip sous Wine (PyInstaller).
- `test_scenarios.py` : joue le premier lancement dans un bureau virtuel Wine (jeu introuvable, Steam, Epic,
  Game Pass, jeu incomplet, PC sans Visual C++, dossier avec accents) ; `test_interactions.py` : souris, menu, écrans.
  Lancement : `./essais.sh` puis `./essais.sh WINEDLLOVERRIDES=msvcp140=n S11 S12` (rapport dans
  `wineprefix/drive_c/essais/sorties/rapport.txt`).

Code de ce dépôt : licence MIT (`LICENSE`). Elle ne couvre ni Outer Wilds ni ses fichiers, qui restent à leurs auteurs.

Le zip embarque des bibliothèques tierces (Python, numpy, UnityPy, FMOD…) : leurs licences sont dans `LICENCES-TIERS.txt`.

Projet de fan gratuit, non officiel, sans lien avec Mobius Digital ni Annapurna Interactive. Outer Wilds leur appartient.
« This work is unofficial Fan Content created under permission from the Mobius Digital Fan Content Policy.
It includes materials which are the property of Mobius Digital and it is neither approved nor endorsed by Mobius Digital. »

Politique de Mobius Digital sur les créations de fans : https://www.mobiusdigitalgames.com/fan-content-policy.html
