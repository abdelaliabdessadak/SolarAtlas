"""
SolarAtlas – Étape 2 : téléchargement CAMS (ciel clair + ciel réel) pour chaque commune.

Entrée : data/raw/sig/communes_TTA.geojson  (fourni par la mission B, colonne 'code')
Sortie : data/processed/communes_points.csv          (un point par commune)
         data/raw/satellite/cams/communes/<code>_<année>.csv  (un fichier par commune et par an)

Le script peut être relancé à tout moment : les fichiers déjà téléchargés sont sautés.
Lancer depuis le dossier du projet :  python scripts\\02_download_cams_communes.py
"""
from pathlib import Path
import time
import cdsapi
import geopandas as gpd

GEOJSON = Path("data/raw/sig/communes_TTA.geojson")
POINTS = Path("data/processed/communes_points.csv")
OUT = Path("data/raw/satellite/cams/communes")
YEARS = range(2015, 2025)          # 2015 à 2024 inclus
CODE_COL = "code"                  # nom de la colonne du code HCP dans le GeoJSON

OUT.mkdir(parents=True, exist_ok=True)
POINTS.parent.mkdir(parents=True, exist_ok=True)

# 1. Un point représentatif par commune (toujours à l'intérieur du polygone)
communes = gpd.read_file(GEOJSON).to_crs(4326)
pts = communes.geometry.representative_point()
points = communes[[CODE_COL]].copy()
points["lat"] = pts.y.round(4)
points["lon"] = pts.x.round(4)
points.to_csv(POINTS, index=False)
print(f"{len(points)} communes -> {POINTS}")

# 2. Téléchargement, une requête par commune et par année
client = cdsapi.Client()
total = len(points) * len(YEARS)
done = 0
for _, p in points.iterrows():
    for year in YEARS:
        done += 1
        target = OUT / f"{p[CODE_COL]}_{year}.csv"
        if target.exists() and target.stat().st_size > 0:
            continue
        request = {
            "sky_type": "observed_cloud",
            "location": {"longitude": float(p.lon), "latitude": float(p.lat)},
            "altitude": ["-999"],
            "date": [f"{year}-01-01/{year}-12-31"],
            "time_step": "1day",
            "time_reference": "universal_time",
            "data_format": "csv",
        }
        for attempt in range(3):
            try:
                client.retrieve("cams-solar-radiation-timeseries", request).download(str(target))
                print(f"[{done}/{total}] {p[CODE_COL]} {year} OK")
                break
            except Exception as e:
                print(f"[{done}/{total}] {p[CODE_COL]} {year} erreur (essai {attempt + 1}/3) : {e}")
                time.sleep(30)

print("Terminé. Relancer le script pour reprendre les fichiers manquants éventuels.")
