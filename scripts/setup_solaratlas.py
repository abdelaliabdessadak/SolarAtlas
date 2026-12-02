"""
SolarAtlas – création de l'arborescence du projet.
Lancer une seule fois, depuis la racine du projet :
    python scripts/setup_solaratlas.py
"""
from pathlib import Path

FOLDERS = [
    "data/raw/hcp",                    # fichiers HCP d'origine (ne jamais modifier)
    "data/raw/sig",                    # limites communales (GeoJSON, colonne 'code')
    "data/raw/satellite/cams",         # rayonnement réel + ciel clair (CAMS)
    "data/processed",                  # tableaux nettoyés, une ligne par commune
    "outputs/tables",                  # tableaux finaux
    "outputs/figures",                 # graphiques
    "outputs/maps",                    # cartes
    "docs",                            # rapport, présentation
]

for f in FOLDERS:
    Path(f).mkdir(parents=True, exist_ok=True)

print("Arborescence créée dans :", Path(".").resolve())
