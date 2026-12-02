# SolarAtlas – Tanger-Tétouan-Al Hoceima

Potentiel solaire réel des 146 communes de la région Tanger-Tétouan-Al Hoceima (2015-2024), séparation des pertes dues aux nuages et aux aérosols, et indice de priorité croisé avec les besoins des ménages (HCP, RGPH 2024).

Datathon Data-Territoires 2026 (HCP, FST Tanger), thème 03 « Ressources naturelles et risques climatiques ».

**Équipe SolarAtlas** : Abdelali Abdessadak, Chaimae Taib, Youssra Salih. Encadrant : Pr Hicham Ghennioui (FST Fès, USMBA).

**Atlas interactif en ligne : https://abdelaliabdessadak.github.io/SolarAtlas/**

Rapport : [`docs/SolarAtlas_Rapport.pdf`](docs/SolarAtlas_Rapport.pdf) · Présentation : [`docs/SolarAtlas_Presentation.pdf`](docs/SolarAtlas_Presentation.pdf) · Fiches action : [`docs/SolarAtlas_Fiches_action.pdf`](docs/SolarAtlas_Fiches_action.pdf)

## Résultats clés

- Rayonnement réellement reçu : 1 924 kWh/m²/an en moyenne (1 754 à 2 109).
- Pertes, en part du ciel pur : nuages 13,1 %, aérosols 4,2 %.
- 9 communes prioritaires quel que soit le jeu de poids (Rif central, provinces d'Al Hoceima et de Chefchaouen) : 85 941 habitants, dont 84 445 dans un logement sans eau courante.
- Pompage solaire de l'eau potable de ces habitants : environ 303 kWc (fourchette 152 à 1 011 kWc), estimation indicative.
- Levier technique : 110 communes standard, 29 stockage renforcé, 10 nettoyage renforcé (3 cumulent les deux).

## Contenu

`SolarAtlas_atlas_interactif.html` : l'atlas complet (carte, fiche par commune, classement, dimensionnement du pompage). Il s'ouvre d'un double-clic, sans connexion internet. Le dictionnaire des données est dans [`data/DICTIONNAIRE.md`](data/DICTIONNAIRE.md).


```
scripts/
  setup_solaratlas.py           crée l'arborescence du projet
  01_test_cams.py               test d'accès au service CAMS (un mois, Tanger)
  02_download_cams_communes.py  CAMS, une requête par commune et par an (2015-2024)
  02b_download_cams_rapide.py   CAMS, une requête par commune pour 10 ans, reprise automatique si quota atteint
  03_aggregate_cams.py          moyennes annuelles par commune
  04_aod_maiac_communes.py      AOD 550 nm et vapeur d'eau MAIAC mensuelles (Google Earth Engine), pixels marins exclus
  05_decomposition_pertes.py    décomposition aérosols / nuages (Bird ; Solis en borne haute)
  05b_validation_sites.py       validation sur 4 sites (2024)
  05c_sensibilite.py            sensibilité à l'Ångström et à l'incertitude de l'AOD
  06_indice_priorite.py         indice de priorité, robustesse (10 000 jeux de poids), levier technique, cartes
  07_dimensionnement_pompage.py puissance PV indicative pour le pompage de l'eau potable des communes prioritaires
  check_aod.py                  contrôle : communes à l'AOD la plus forte
data/
  raw/sig/communes_TTA.geojson                    146 communes, colonne 'code' = code HCP
  raw/hcp/solaratlas_communes_TTA_RGPH2024.csv    indicateurs RGPH 2024
  processed/communes_points.csv                   point représentatif de chaque commune (script 02)
  processed/aod_communes_moyennes.csv             AOD et vapeur d'eau moyennes par commune (script 04)
  processed/cams_communes_moyennes.csv            rayonnement CAMS moyen par commune (script 03)
  processed/aod_communes_mensuel.csv              AOD et vapeur d'eau MAIAC, 146 communes x 120 mois (script 04)
  processed/pertes_communes_mensuel.csv           G0, Gcs, G et pertes, 146 communes x 120 mois (script 05)
  processed/pertes_communes_moyennes.csv          pertes moyennes 2015-2024 par commune (script 05)
outputs/
  tables/indice_priorite_communes.csv             résultat final, une ligne par commune
  tables/dimensionnement_pompage.csv              pompage solaire des 9 communes prioritaires (3 scénarios)
  tables/validation_sites_2024.csv                validation sur 4 sites
  tables/sensibilite_aerosols_2024.csv            test de sensibilité
  maps/                                           cartes PNG
  figures/validation_sites_2024.png               figure de validation
docs/
  SolarAtlas_Rapport.pdf                          rapport
  SolarAtlas_Presentation.pdf                     support de présentation
  SolarAtlas_Fiches_action.pdf                    fiches action des 9 communes prioritaires
requirements.txt
```

## Installation

```
python -m venv .venv
.venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (Linux, macOS)
pip install -r requirements.txt
```

Comptes nécessaires :
- Atmosphere Data Store (Copernicus) : clé API dans `~/.cdsapirc`, licence CAMS acceptée.
- Google Earth Engine : projet Cloud enregistré ; remplacer `PROJECT` en tête des scripts 04, 05b et 05c par votre identifiant.

## Exécution

Depuis la racine du projet :

```
python scripts/02b_download_cams_rapide.py     (ou 02 ; plusieurs heures, relançable)
python scripts/03_aggregate_cams.py
python scripts/04_aod_maiac_communes.py        (environ 30 min)
python scripts/05_decomposition_pertes.py      (20 à 40 min)
python scripts/06_indice_priorite.py
python scripts/07_dimensionnement_pompage.py
```

Le script 02b a besoin de `data/processed/communes_points.csv`, créé au démarrage du script 02 (lancer 02 quelques secondes puis l'arrêter suffit).

Validation et sensibilité, indépendantes du reste : `05b_validation_sites.py`, puis `05c_sensibilite.py`.

## Méthode en bref

- Ciel réel G et ciel clair Gcs : CAMS. Ciel pur G0 = Gcs / T, où T est la transmission des aérosols calculée chaque mois avec le modèle de Bird (pvlib, pas de 10 min), AOD et vapeur d'eau MAIAC, Ångström 0,45.
- Perte aérosols = (G0 − Gcs) / G0 ; perte nuages = (Gcs − G) / G0.
- Indice = 30 % solaire + 70 % besoins (sans eau courante 35 %, part rurale 25 %, bois de cuisson 20 %, distance à la route 20 %), indicateurs normalisés min-max.
- Levier : stockage si nuages ≥ moyenne + 1 point ; nettoyage si aérosols ≥ moyenne + 0,5 point.

## Pour une autre région

Fournir un GeoJSON des communes avec une colonne `code` et le fichier HCP correspondant (mêmes colonnes), puis relancer la chaîne. Aucun paramètre n'est propre à la région, sauf l'exposant d'Ångström régional (0,45), à revoir ailleurs.

## Limites

Limites communales GADM (découpage 2009) recodées sur 2024 ; Ajdir, Belyounech et Hjar Ennhal représentées par un cercle de 3 km. Un point CAMS par commune. Incertitude MAIAC ±(0,05 + 0,15 × AOD).

## Sources

Copernicus CAMS Radiation Service ; NASA MODIS MAIAC MCD19A2 ; HCP, RGPH 2024 ; GADM 4.1 ; pvlib.

Les séries CAMS brutes (1 460 fichiers) ne sont pas versionnées : elles se régénèrent avec le script 02b.

## Licence

Code sous licence MIT. Les données restent soumises aux conditions de leurs producteurs (Copernicus, NASA, HCP, GADM).
