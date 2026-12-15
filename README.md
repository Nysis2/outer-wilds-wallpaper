<div align="center">

# Outer Wilds Wallpaper

**Le système solaire d'Outer Wilds, vivant, derrière vos icônes.**<br>
Fond d'écran animé pour Windows : la boucle de 22 minutes en temps réel, sur un ou plusieurs écrans.

[![Dernière version](https://img.shields.io/github/v/release/Nysis2/outer-wilds-wallpaper?label=version&color=e8772e)](../../releases/latest)
[![Téléchargements](https://img.shields.io/github/downloads/Nysis2/outer-wilds-wallpaper/total?color=e8772e)](../../releases)
![Windows 10 | 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4?logo=windows)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

[**Télécharger**](../../releases/latest) · [Installation](#installation) · [Utilisation](#utilisation) · [Dépannage](#dépannage) · [Développement](#développement)

![Le système solaire au début de la boucle](.github/images/apercu.jpg)

</div>

> [!IMPORTANT]
> **Il faut posséder Outer Wilds** (Steam ou Epic Games), installé sur le PC. Ce dépôt et le zip ne contiennent
> aucun fichier du jeu : au premier lancement, le programme lit votre copie du jeu et en tire les modèles, textures et
> sons dont il a besoin. La version Xbox / Game Pass n'est pas prise en charge (fichiers verrouillés).

## Fonctionnalités

| | |
|---|---|
| 🌞 **La boucle complète** | Les 22 minutes en temps réel : planètes en orbite, Lune quantique, comète, jusqu'au Soleil en géante rouge. |
| 🖱️ **Interactif** | Cliquez sur un astre pour le suivre, molette pour zoomer, glisser pour tourner autour, directement sur le bureau. |
| 📡 **Signalscope** | En zoomant sur un astre, on entend le signal du voyageur qui s'y trouve. |
| 🖥️ **Multi-écran** | Un seul panorama réparti sur les écrans choisis, en cliquant sur leur schéma. |
| ⚡ **Léger** | 30 images/s, rendu suspendu sur un écran couvert par un jeu ou une fenêtre agrandie. |
| 🪟 **Windows moderne** | Fonctionne jusqu'à Windows 11 26H2 (présentation DirectX 11, comme Wallpaper Engine), sur cartes NVIDIA, AMD et Intel. |

<p align="center">
  <img src=".github/images/geante-rouge.jpg" alt="Fin de la boucle : le Soleil devenu géante rouge" width="100%">
  <br><sub>Fin de la boucle : le Soleil en géante rouge.</sub>
</p>

## Installation

1. Téléchargez **`OuterWildsWallpaper.zip`** dans la [dernière version](../../releases/latest), puis dézippez-le.
2. Lancez **`OuterWildsWallpaper.exe`**.
   Windows peut afficher « Windows a protégé votre ordinateur » (programme non signé) :
   **Informations complémentaires**, puis **Exécuter quand même**.
3. Choisissez vos écrans et le lancement avec Windows, puis cliquez sur **Installer**.

<p align="center">
  <img src=".github/images/installation.png" alt="Fenêtre d'installation" width="420">
</p>

4. Au premier lancement, le jeu est cherché automatiquement (Steam, Epic), puis préparé en une à deux minutes.
   Une question porte sur l'extension *Echoes of the Eye* : sans elle, rien n'en est montré.

Le programme s'installe dans `%LOCALAPPDATA%\Programs\OuterWildsWallpaper`, avec un raccourci dans le menu
Démarrer. Le dossier dézippé peut ensuite être supprimé. Il s'occupe aussi de ce qui manque :

- **Visual C++ Redistributable** : téléchargé chez Microsoft et installé s'il est absent ;
- **Wallpaper Engine / Lively** : proposés à la fermeture s'ils sont ouverts, car ils occupent la même place derrière les icônes.

**Désinstaller** : *Paramètres > Applications > Fond d'écran Outer Wilds*, ou *Désinstaller…* dans le menu de l'icône.

## Utilisation

### Sur le bureau

| Action | Effet |
|---|---|
| Clic sur un astre | Zoom et suivi de l'astre |
| Clic dans le vide | Retour à la vue d'ensemble |
| Molette | Zoom / dézoom (sur le Soleil : un voyageur de plus à chaque cran en arrière) |
| Glisser | Tourner autour de l'astre suivi |
| <kbd>Espace</kbd> deux fois | Saut de la Lune quantique, quand on la suit |

### Icône près de l'horloge

| Entrée | |
|---|---|
| **Pause** | Fige l'animation |
| **Son du Signalscope** | Active ou coupe le son |
| **Réglages…** | Écrans et lancement avec Windows |
| **Revenir à la vue d'ensemble** | Recentre la caméra |
| **Ouvrir le journal** | Pour comprendre un problème |
| **Désinstaller…** | Retire le programme de ce PC |

Les écrans branchés ou débranchés sont pris en compte seuls, en une dizaine de secondes.

## Dépannage

| Problème | Solution |
|---|---|
| Fond noir ou absent | Ouvrir le journal : la ligne `affichage essayé` indique la méthode choisie. Essayer `OW_AFFICHAGE=copie`, puis `ancien`. |
| Jeu introuvable | Le programme demande son dossier : choisir celui qui contient `OuterWilds.exe`. |
| Le jeu a changé (mise à jour, extension achetée) | Quitter le fond, supprimer `%LOCALAPPDATA%\OuterWildsWallpaper\assets`, relancer. |
| Un écran ne doit pas avoir le fond | *Réglages…* dans le menu de l'icône, ou `ecrans_exclus` dans `reglages.json`. |

Fichiers utiles, dans `%LOCALAPPDATA%\OuterWildsWallpaper` : `journal.txt` (journal), `reglages.json` (réglages),
`assets\` (fichiers préparés depuis le jeu, environ 250 Mo).

<details>
<summary><b>Options avancées</b> (ligne de commande et variables d'environnement)</summary>

| | |
|---|---|
| `--fenetre 1600x450` | Dans une fenêtre normale, pour essayer (ou comme fond « Application » de Wallpaper Engine) |
| `--capture image.png [T]` | Dessine l'instant `T` de la boucle (en secondes, 60 par défaut) dans une image, puis quitte |
| `OW_AFFICHAGE=dxgi\|copie\|ancien` | Impose la méthode d'affichage (automatique par défaut) |
| `OW_SOURIS=crochet` | Lit la souris par un crochet système au lieu de Raw Input |
| `OW_ASSETS=<dossier>` | Utilise des fichiers déjà préparés |
| `OW_INSTALLATION=0` | Ne propose pas l'installation (essais) |

</details>

## Comment ça marche

```mermaid
flowchart LR
    A["Copie du jeu<br/>(Steam / Epic)"] -->|"extraction/<br/>recette.json + empreintes"| B["assets<br/>%LOCALAPPDATA%"]
    B --> C["Moteur<br/>Python + OpenGL"]
    C -->|"WGL_NV_DX_interop2<br/>ou copie"| D["Chaîne d'échange<br/>DirectX 11"]
    D --> E["Bureau Windows<br/>derrière les icônes"]
```

- **Rien du jeu n'est redistribué.** `extraction/recette.json` liste les objets à relire dans les fichiers du jeu
  (noms, numéros, empreintes SHA-256). Chaque fichier refait est vérifié par son empreinte avant d'être utilisé.
  Seules des données chiffrées (orbites, positions, réglages des matériaux) sont livrées.
- **Affichage.** Depuis Windows 11 24H2, une fenêtre OpenGL classique placée derrière les icônes n'est plus affichée.
  L'image est donc présentée par une chaîne d'échange DirectX 11 « flip » (`src/affichage_dxgi.py`). Selon la carte,
  le programme partage directement la texture, la copie par la mémoire, ou revient à l'ancienne méthode (Windows 10, Wine).
- **Souris.** Les clics sur le bureau sont lus en Raw Input, sans ralentir le curseur du reste du système.

## Développement

### Structure

```text
├── src/          moteur de rendu (Python, OpenGL, shaders GLSL) et intégration Windows
├── extraction/   outil qui refait les fichiers depuis le jeu de la personne (recette, préparation)
├── packaging/    construction de l'exe et du zip (PyInstaller), textes livrés dans le zip
├── tests/        scénarios de premier lancement et d'interactions, joués sous Wine
└── LICENSE
```

### Lancer depuis les sources

Avec Python 3.12 sous Windows. Les fichiers du jeu doivent avoir été préparés une fois, par exemple par l'exe publié.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r packaging\requirements-windows.txt
$env:OW_ASSETS = "$env:LOCALAPPDATA\OuterWildsWallpaper\assets"
.venv\Scripts\python src\wallpaper_win.py --fenetre 1600x450
```

### Construire le zip

```powershell
# Windows : -Donnees = dossier des données chiffrées (par exemple « donnees » d'une version publiée)
.\packaging\construire-windows.ps1 -Donnees <dossier> [-Version 1.3]
```

```bash
# Linux, sous Wine (Python 3.12 dans le préfixe, dl/wine.path)
packaging/construire-partage.sh
```

Le zip est écrit dans `dist-partage/`. Un garde-fou arrête la construction si un fichier du jeu s'y trouve.
Le numéro de version vient du dernier tag git (`v1.3` donne `1.3`).

### Tests

Les scénarios du premier lancement (jeu introuvable, Steam, Epic, Game Pass, jeu incomplet, PC sans Visual C++,
dossier avec accents) se jouent dans un bureau virtuel Wine, sur le zip construit :

```bash
tests/essais.sh                                   # tous les scénarios
tests/essais.sh WINEDLLOVERRIDES=msvcp140=n S11 S12
```

Le rapport est écrit dans `wineprefix/drive_c/essais/sorties/rapport.txt`. `tests/test_interactions.py` pilote la
souris, le menu et les écrans d'un exe lancé ; `tests/test_preparation.py` photographie la fenêtre de préparation.

## Licence et mentions

Le code de ce dépôt est sous [licence MIT](LICENSE). Elle ne couvre ni Outer Wilds ni ses fichiers, qui restent à
leurs auteurs. Le zip embarque des bibliothèques tierces (Python, numpy, UnityPy, FMOD…), dont les licences sont
réunies dans `LICENCES-TIERS.txt`.

Projet de fan gratuit et non officiel, sans lien avec Mobius Digital ni Annapurna Interactive. Outer Wilds leur appartient.

> This work is unofficial Fan Content created under permission from the Mobius Digital
> [Fan Content Policy](https://www.mobiusdigitalgames.com/fan-content-policy.html). It includes materials which are the
> property of Mobius Digital and it is neither approved nor endorsed by Mobius Digital.
