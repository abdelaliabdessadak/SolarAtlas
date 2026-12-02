"""
SolarAtlas – Étape 4 (v2) : aérosols et vapeur d'eau MENSUELS par commune (MODIS MAIAC, 1 km),
via Google Earth Engine. Ce sont les entrées du modèle de ciel clair (script 05).

Source : MODIS/061/MCD19A2_GRANULES
  Optical_Depth_055     AOD à 550 nm              (facteur 0,001)
  AngstromExp_470-780   exposant d'Ångström        (facteur 0,0001) -> convertir l'AOD vers 700 nm
  Column_WV             vapeur d'eau précipitable  (facteur 0,001, en cm)

Deux modes :
  python scripts\\04_aod_maiac_communes.py --test
      -> 12 valeurs mensuelles 2024 autour de Tanger, sans GeoJSON.
  python scripts\\04_aod_maiac_communes.py
      -> toutes les communes, chaque mois de 2015 à 2024.
         Nécessite data/raw/sig/communes_TTA.geojson (colonne 'code').

Sorties (mode complet) :
  data/processed/aod_communes_mensuel.csv   code, annee, mois, aod550, angstrom, wv_cm
  data/processed/aod_communes_moyennes.csv  une ligne par commune (moyennes 2015-2024)
"""
import sys
import json
from pathlib import Path
import ee
import pandas as pd

PROJECT = "votre-projet-earth-engine"
GEOJSON = Path("data/raw/sig/communes_TTA.geojson")
CODE_COL = "code"
YEARS = range(2015, 2025)
SCALE = 1000

BANDS = {  # nom MODIS -> (nom court, facteur d'échelle)
    "Optical_Depth_055": ("aod550", 0.001),
    "AngstromExp_470-780": ("angstrom", 0.0001),
    "Column_WV": ("wv_cm", 0.001),
}

ee.Initialize(project=PROJECT)
COL = ee.ImageCollection("MODIS/061/MCD19A2_GRANULES").select(list(BANDS))

# v3 : masque terre/mer tiré de MAIAC lui-même. MAIAC ne calcule l'exposant d'Ångström qu'avec
# son algorithme « eau » : tout pixel ayant reçu un Ångström en 2020 est un pixel marin ou côtier.
# Ces pixels surestiment l'AOD des communes littorales : on les exclut.
# Une commune sans aucun pixel terrestre restant reçoit une valeur vide, comblée ensuite
# par le script 05 (interpolation puis moyenne régionale du mois).
WATER = (COL.filterDate("2020-01-01", "2021-01-01").select("AngstromExp_470-780")
         .count().unmask(0).gt(0))
LAND = WATER.Not()


def year_image(year):
    """Une image de 36 bandes : 3 variables x 12 mois (ex. aod550_m01 ... wv_cm_m12)."""
    imgs = []
    for m in range(1, 13):
        start = ee.Date.fromYMD(year, m, 1)
        mean = COL.filterDate(start, start.advance(1, "month")).mean().updateMask(LAND)
        for band, (short, factor) in BANDS.items():
            imgs.append(mean.select(band).multiply(factor).rename(f"{short}_m{m:02d}"))
    return ee.Image.cat(imgs)


def to_rows(props, code, year):
    rows = []
    for m in range(1, 13):
        r = {"code": code, "annee": year, "mois": m}
        for short, _ in BANDS.values():
            r[short] = props.get(f"{short}_m{m:02d}")
        rows.append(r)
    return rows


# ---------- Mode test : Tanger, 2024 ----------
if "--test" in sys.argv:
    zone = ee.Geometry.Point([-5.80, 35.77]).buffer(5000)
    props = year_image(2024).reduceRegion(
        reducer=ee.Reducer.mean(), geometry=zone, scale=SCALE, maxPixels=1e9
    ).getInfo()
    df = pd.DataFrame(to_rows(props, "Tanger_test", 2024)).round(3)
    print(df.to_string(index=False))
    print("\nOrdres de grandeur attendus : aod550 0,05-0,4 ; angstrom 0,3-1,8 ; wv_cm 0,5-3.")
    sys.exit(0)


# ---------- Mode complet : toutes les communes ----------
import geopandas as gpd

communes = gpd.read_file(GEOJSON).to_crs(4326)[[CODE_COL, "geometry"]]
communes[CODE_COL] = communes[CODE_COL].astype(str)
communes["geometry"] = communes.geometry.simplify(0.001, preserve_topology=True)
fc = ee.FeatureCollection(json.loads(communes.to_json()))

rows = []
for year in YEARS:
    stats = year_image(year).reduceRegions(
        collection=fc, reducer=ee.Reducer.mean(), scale=SCALE
    ).getInfo()
    for f in stats["features"]:
        p = f["properties"]
        rows.append(to_rows(p, p[CODE_COL], year))
    print(f"{year} : {len(stats['features'])} communes traitées")

out = Path("data/processed")
out.mkdir(parents=True, exist_ok=True)
mensuel = pd.DataFrame([r for block in rows for r in block])
mensuel.to_csv(out / "aod_communes_mensuel.csv", index=False)

moy = (mensuel.groupby("code")[["aod550", "angstrom", "wv_cm"]].mean()
       .round(4).reset_index())
moy.to_csv(out / "aod_communes_moyennes.csv", index=False)
print(moy.describe())
print(f"\n{len(moy)} communes -> {out}")
