# Fabrique dist-partage\OuterWildsWallpaper (version à partager, SANS fichiers du jeu) et le zip, sous Windows.
# Équivalent de construire-partage.sh (Wine), avec les sources de ce dépôt (src\ et extraction\).
#
#   .\packaging\construire-windows.ps1 -Donnees <dossier> [-Version 1.3]
#
# -Version : numéro affiché dans Paramètres > Applications (version.json) ; par défaut le dernier tag git
#            (v1.2 -> « 1.2 » ; avec des commits depuis le tag : « 1.2-3-gabc1234 »).
# -Donnees : dossier des données chiffrées (proxies.json, scene_proxies.json…, extra\sun, extra\stars),
#            par exemple le dossier « donnees » d'une version déjà publiée, ou ~/Documents/dev/outer-wilds-assets/proxies.
# Prérequis : Python 3.12 avec un .venv : py -3.12 -m venv .venv ; .venv\Scripts\pip install -r packaging\requirements-windows.txt
param(
    [Parameter(Mandatory = $true)][string]$Donnees,
    [string]$Licences = "",     # LICENCES-TIERS.txt déjà assemblé (sinon : en-tête seul + licences trouvées dans le .venv)
    [string]$Version = ""
)
$ErrorActionPreference = "Stop"
$Racine = Split-Path $PSScriptRoot -Parent
Set-Location $Racine
if (-not $Version) {
    $Version = (git describe --tags 2>$null) -replace '^v', ''
    if (-not $Version) { $Version = "0" }
}
"version : $Version"
$py = Join-Path $Racine ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Pas de .venv : py -3.12 -m venv .venv ; .venv\Scripts\pip install -r packaging\requirements-windows.txt" }

if (-not (Test-Path packaging\outer-wilds.ico)) { & $py packaging\icone.py packaging\outer-wilds.ico }
Remove-Item -Recurse -Force build, dist-partage -ErrorAction SilentlyContinue
& $py -m PyInstaller --noconfirm --log-level WARN --distpath dist-partage packaging\OuterWildsWallpaper.spec
if ($LASTEXITCODE) { throw "PyInstaller a échoué" }

$D = "dist-partage\OuterWildsWallpaper"
Copy-Item extraction\recette.json $D
$fichiers = "proxies.json", "scene_proxies.json", "eye.json", "bodies.json", "sail_anim.json", "meteor.json",
            "bh_fragments.json", "extra\sun\sun_curves.json", "extra\sun\surface_materials.json", "extra\stars\stars.npz"
foreach ($f in $fichiers) {
    $src = Join-Path $Donnees $f
    if (-not (Test-Path $src)) { throw "donnée manquante : $src" }
    $dst = Join-Path "$D\donnees" $f
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    Copy-Item $src $dst
}
Copy-Item packaging\outer-wilds.ico $D
Copy-Item packaging\LISEZMOI.txt "$D\LISEZMOI.txt"
# numéro de version (lu par installation_win : Paramètres > Applications, journal)
[IO.File]::WriteAllText((Join-Path $Racine "$D\version.json"), (@{ version = $Version } | ConvertTo-Json -Compress),
                        (New-Object Text.UTF8Encoding $false))
# Visual C++ : numpy livre une copie de msvcp140 (renommée) ; on la met aussi sous son vrai nom
$m = Get-ChildItem "$D\_internal\numpy.libs\msvcp140-*.dll" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($m) { Copy-Item $m.FullName "$D\_internal\msvcp140.dll" }
if ($Licences) { Copy-Item $Licences "$D\LICENCES-TIERS.txt" }
else {
    $L = "$D\LICENCES-TIERS.txt"
    Get-Content packaging\LICENCES-TIERS-entete.txt -Raw | Set-Content $L -Encoding utf8
    $sp = ".venv\Lib\site-packages"
    Get-ChildItem $sp -Directory -Filter *.dist-info | ForEach-Object {
        Get-ChildItem $_.FullName -Recurse -File | Where-Object { $_.Name -match '^(licen|copying|notice)' } | ForEach-Object {
            Add-Content $L "`n`n==================== $($_.Directory.Name) ====================`n" -Encoding utf8
            Get-Content $_.FullName -Raw | Add-Content $L -Encoding utf8
        }
    }
}
# garde-fou : aucun fichier du jeu dans le dossier à partager
$jeu = Get-ChildItem $D -Recurse -File | Where-Object { $_.Extension -in ".wav", ".png" -or $_.FullName -match '\\(meshes|textures)\\' }
if ($jeu) { $jeu | Select-Object -First 10 FullName; throw "des fichiers du jeu sont dans $D" }
Compress-Archive -Path $D -DestinationPath dist-partage\OuterWildsWallpaper.zip -Force
"{0:N0} Mo, zip {1:N0} Mo" -f ((Get-ChildItem $D -Recurse -File | Measure-Object Length -Sum).Sum / 1MB),
    ((Get-Item dist-partage\OuterWildsWallpaper.zip).Length / 1MB)
