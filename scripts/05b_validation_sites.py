"""
SolarAtlas – Étape 5b : validation de la méthode sur 4 sites contrastés, année 2024.

Pour chaque site et chaque mois :
  - télécharge CAMS (ciel clair McClear + ciel réel), journalier 2024
  - calcule AOD 550, Ångström et vapeur d'eau mensuels (MODIS MAIAC, Earth Engine, cercle de 5 km)
  - décompose les pertes : aérosols / nuages
  - CONTRÔLE : compare le ciel clair Solis (AOD réel) au ciel clair McClear (CAMS)

Lancer depuis le dossier du projet :  python scripts\\05b_validation_sites.py
Sorties :
  outputs/tables/validation_sites_2024.csv
  outputs/figures/validation_sites_2024.png
"""
import io
from pathlib import Path
import numpy as np
import pandas as pd
import pvlib
import cdsapi
import ee
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT = "votre-projet-earth-engine"
YEAR = 2024
SITES = {  # nom : (latitude, longitude) — coordonnées approximatives des villes
    "Tanger (littoral atlantique)": (35.77, -5.80),
    "Al Hoceima (littoral méditerranéen)": (35.25, -3.93),
    "Chefchaouen (montagne du Rif)": (35.17, -5.27),
    "Ksar El Kébir (plaine intérieure)": (35.00, -5.90),
}
# MAIAC ne fournit l'exposant d'Ångström qu'au-dessus de la mer : on utilise une valeur régionale
# unique pour toutes les communes (médiane des valeurs côtières 2024), pour un traitement homogène.
ANGSTROM_REGIONAL = 0.45
RAW = Path("data/raw/satellite/cams/validation")
TABLES, FIGS = Path("outputs/tables"), Path("outputs/figures")
for d in (RAW, TABLES, FIGS):
    d.mkdir(parents=True, exist_ok=True)

ee.Initialize(project=PROJECT)
COL = ee.ImageCollection("MODIS/061/MCD19A2_GRANULES").select(
    ["Optical_Depth_055", "AngstromExp_470-780", "Column_WV"])


# ---------- Données ----------
def get_cams(name, lat, lon):
    target = RAW / f"{name.split()[0]}_{YEAR}.csv"
    if not target.exists():
        cdsapi.Client().retrieve("cams-solar-radiation-timeseries", {
            "sky_type": "observed_cloud",
            "location": {"longitude": lon, "latitude": lat},
            "altitude": ["-999"],
            "date": [f"{YEAR}-01-01/{YEAR}-12-31"],
            "time_step": "1day", "time_reference": "universal_time", "data_format": "csv",
        }).download(str(target))
    lines = target.read_text(encoding="utf-8").splitlines()
    alt = next((float(l.split(":")[1].split()[0]) for l in lines if l.startswith("# Altitude")), 0.0)
    h = max(i for i, l in enumerate(lines) if l.startswith("#"))
    header = lines[h].lstrip("#").strip()
    df = pd.read_csv(io.StringIO("\n".join([header] + lines[h + 1:])), sep=";" if ";" in header else "\t")
    df.columns = [c.strip() for c in df.columns]
    df["mois"] = pd.to_datetime(df["Observation period"].str.slice(0, 10)).dt.month
    m = df.groupby("mois").agg(ghi=("GHI", "sum"), cs=("Clear sky GHI", "sum")).reset_index()
    m[["ghi", "cs"]] /= 1000
    return m, alt


def get_aod(lat, lon):
    zone = ee.Geometry.Point([lon, lat]).buffer(5000)
    imgs = []
    for mth in range(1, 13):
        start = ee.Date.fromYMD(YEAR, mth, 1)
        mean = COL.filterDate(start, start.advance(1, "month")).mean()
        imgs += [mean.select("Optical_Depth_055").multiply(0.001).rename(f"aod_{mth}"),
                 mean.select("AngstromExp_470-780").multiply(0.0001).rename(f"ang_{mth}"),
                 mean.select("Column_WV").multiply(0.001).rename(f"wv_{mth}")]
    p = ee.Image.cat(imgs).reduceRegion(ee.Reducer.mean(), zone, 1000, maxPixels=1e9).getInfo()
    return pd.DataFrame([{"mois": m, "aod550": p.get(f"aod_{m}"), "angstrom": p.get(f"ang_{m}"),
                          "wv_cm": p.get(f"wv_{m}")} for m in range(1, 13)])


def fill_gaps(a):
    """Comble les mois sans donnée MAIAC (fréquent en montagne l'hiver) et le signale."""
    a = a.sort_values("mois").copy()
    for c in ("aod550", "angstrom", "wv_cm"):
        a[c] = pd.to_numeric(a[c], errors="coerce")
    a["donnee_comblee"] = a[["aod550", "wv_cm"]].isna().any(axis=1)   # Ångström exclu : toujours fixé
    for c in ("aod550", "wv_cm"):
        a[c] = a[c].interpolate(limit_direction="both")
    a["angstrom_maiac"] = a["angstrom"]
    a["angstrom"] = ANGSTROM_REGIONAL
    if a.donnee_comblee.any():
        print(f"   mois comblés : {a.loc[a.donnee_comblee, 'mois'].tolist()}")
    return a


# ---------- Modèle de ciel clair ----------
def solis_month_kwh(lat, lon, alt, month, aod550, angstrom, wv_cm):
    """Ciel clair Solis intégré sur le mois (kWh/m²), avec et sans aérosols."""
    times = pd.date_range(f"{YEAR}-{month:02d}-01", f"{YEAR}-{month:02d}-{pd.Period(f'{YEAR}-{month}').days_in_month} 23:50",
                          freq="10min", tz="UTC")
    sol = pvlib.solarposition.get_solarposition(times, lat, lon, altitude=alt)
    elev = sol["apparent_elevation"].clip(lower=0)
    day = elev > 0
    pres = pvlib.atmosphere.alt2pres(alt)
    pw = max(wv_cm, 0.2)
    ang = lambda wl: aod550 * (wl / 550) ** (-angstrom)          # loi d'Ångström
    to_kwh = lambda s: s.where(day, 0).fillna(0).sum() * (10 / 60) / 1000   # W/m² x 10 min -> kWh/m²
    res = {}
    # Modèle 1 : Solis simplifié
    for key, a in (("solis_aer", ang(700)), ("solis_sans_aer", 0.0)):
        res[key] = to_kwh(pvlib.clearsky.simplified_solis(elev, aod700=a, precipitable_water=pw, pressure=pres)["ghi"])
    # Modèle 2 : Bird
    zen = sol["apparent_zenith"].where(day, 89.9)
    am = pvlib.atmosphere.get_relative_airmass(zen)
    for key, (a380, a500) in (("bird_aer", (ang(380), ang(500))), ("bird_sans_aer", (0.0, 0.0))):
        res[key] = to_kwh(pvlib.clearsky.bird(zen, am, a380, a500, pw, pressure=pres)["ghi"])
    return res


# ---------- Calcul ----------
rows = []
for name, (lat, lon) in SITES.items():
    print(f"{name} ...")
    m, alt = get_cams(name, lat, lon)
    m = m.merge(fill_gaps(get_aod(lat, lon)), on="mois")
    for r in m.itertuples():
        s = solis_month_kwh(lat, lon, alt, r.mois, r.aod550, r.angstrom, r.wv_cm)
        sans_aer = r.cs / (s["solis_aer"] / s["solis_sans_aer"])          # estimation Solis
        sans_aer_b = r.cs / (s["bird_aer"] / s["bird_sans_aer"])          # estimation Bird
        rows.append({
            "site": name, "altitude_m": alt, "mois": r.mois, "donnee_comblee": r.donnee_comblee,
            "aod550": r.aod550, "angstrom_maiac": r.angstrom_maiac, "angstrom": r.angstrom, "wv_cm": r.wv_cm,
            "ciel_sans_aer_kwh": sans_aer, "ciel_sans_aer_bird_kwh": sans_aer_b,
            "mcclear_kwh": r.cs, "ghi_reel_kwh": r.ghi,
            "perte_aer_pct": 100 * (sans_aer - r.cs) / sans_aer,
            "perte_aer_bird_pct": 100 * (sans_aer_b - r.cs) / sans_aer_b,
            "perte_nuages_pct": 100 * (r.cs - r.ghi) / sans_aer,
            "perte_nuages_bird_pct": 100 * (r.cs - r.ghi) / sans_aer_b,
            # CONTRÔLE : écart de chaque modèle de ciel clair à McClear (CAMS)
            "ecart_solis_vs_mcclear_pct": 100 * (s["solis_aer"] - r.cs) / r.cs,
            "ecart_bird_vs_mcclear_pct": 100 * (s["bird_aer"] - r.cs) / r.cs,
        })

df = pd.DataFrame(rows).round(3)
df.to_csv(TABLES / f"validation_sites_{YEAR}.csv", index=False)

# ---------- Synthèse annuelle ----------
annual = df.groupby("site").apply(lambda g: pd.Series({
    "altitude_m": g.altitude_m.iloc[0],
    "aod550_moyen": g.aod550.mean(),
    "ghi_reel_kwh_an": g.ghi_reel_kwh.sum(),
    "perte_aer_solis_pct": 100 * (g.ciel_sans_aer_kwh.sum() - g.mcclear_kwh.sum()) / g.ciel_sans_aer_kwh.sum(),
    "perte_aer_bird_pct": 100 * (g.ciel_sans_aer_bird_kwh.sum() - g.mcclear_kwh.sum()) / g.ciel_sans_aer_bird_kwh.sum(),
    "perte_nuages_pct": 100 * (g.mcclear_kwh.sum() - g.ghi_reel_kwh.sum()) / g.ciel_sans_aer_bird_kwh.sum(),
    "ecart_solis_mcclear_moyen_pct": g.ecart_solis_vs_mcclear_pct.mean(),
    "ecart_bird_mcclear_moyen_pct": g.ecart_bird_vs_mcclear_pct.mean(),
    "mois_combles": int(g.donnee_comblee.sum()),
}), include_groups=False).round(2)
print("\n=== Synthèse 2024 ===")
print(annual.to_string())
print("\nCritère de contrôle : écart au ciel clair McClear idéalement < 5 % en moyenne.")
print("La part aérosols retenue = fourchette [Bird ; Solis].")

# ---------- Figure ----------
fig, axes = plt.subplots(1, len(SITES), figsize=(4 * len(SITES), 3.6), sharey=True)
for ax, (name, g) in zip(axes, df.groupby("site", sort=False)):
    ax.bar(g.mois, g.perte_aer_bird_pct, color="#C9A227", label="Aérosols (Bird)")
    ax.bar(g.mois, g.perte_nuages_bird_pct, bottom=g.perte_aer_bird_pct, color="#2F6E91", label="Nuages")
    ax.scatter(g.mois, g.perte_aer_pct, marker="_", s=120, color="#7A5A1E", zorder=3,
               label="Aérosols, borne haute (Solis)")
    ax.set_title(name, fontsize=9)
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("Mois")
axes[0].set_ylabel("Perte de rayonnement (%)")
axes[0].legend(fontsize=7, loc="upper right")
fig.suptitle(f"Pertes de rayonnement solaire par mois, {YEAR}", fontsize=11)
fig.tight_layout()
fig.savefig(FIGS / f"validation_sites_{YEAR}.png", dpi=200)
print(f"\nTableau : {TABLES / f'validation_sites_{YEAR}.csv'}")
print(f"Figure  : {FIGS / f'validation_sites_{YEAR}.png'}")
