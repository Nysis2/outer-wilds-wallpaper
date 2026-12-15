# Fond d'écran animé Outer Wilds (Windows 10 / 11)

Le système solaire d'Outer Wilds en fond d'écran : la boucle de 22 minutes, sur tous les écrans,
avec zoom sur les astres à la souris.

**Ce dépôt ne contient aucun fichier du jeu.** Il faut posséder Outer Wilds (Steam ou Epic) :
au premier lancement, le programme lit votre copie du jeu et en tire les modèles, textures et
sons dont il a besoin. Chaque fichier est contrôlé par une empreinte avant d'être utilisé.

## Installer

1. Télécharger `OuterWildsWallpaper.zip` dans les [versions](../../releases).
2. Dézipper, lancer `OuterWildsWallpaper.exe` : une fenêtre d'installation permet de choisir les écrans
   (clic sur le schéma) et le lancement avec Windows. Le fond s'installe dans `%LOCALAPPDATA%\Programs`,
   avec un raccourci dans le menu Démarrer et une désinstallation dans Paramètres > Applications.
3. Lire `LISEZMOI.txt` pour la souris, l'icône près de l'horloge et le dépannage.

Fonctionne de Windows 10 à Windows 11 26H2, comme Wallpaper Engine : l'image OpenGL est présentée par une
chaîne d'échange DirectX 11 (`src/affichage_dxgi.py`), seule méthode encore affichée derrière les icônes
depuis Windows 11 24H2 / 26H2. Cartes NVIDIA, AMD et Intel (partage direct `WGL_NV_DX_interop2`, sinon copie).

La version Xbox / Game Pass n'est pas prise en charge : le programme la reconnaît et le dit clairement.

## Contenu

- `src/` : le moteur (Python + OpenGL) et le lanceur Windows.
- `extraction/` : l'outil qui refait les fichiers depuis le jeu (`ow_extract.py`, `recette.json`,
  `preparation_win.py`).
- `construire-partage.sh` : fabrique le zip sous Wine (PyInstaller).
- `construire-windows.ps1` : la même chose directement sous Windows
  (`py -3.12 -m venv .venv`, `.venv\Scripts\pip install -r requirements-windows.txt`,
  puis `.\construire-windows.ps1 -Donnees <dossier des données chiffrées>`).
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
