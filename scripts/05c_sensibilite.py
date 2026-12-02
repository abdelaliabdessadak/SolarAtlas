"""
SolarAtlas – Étape 5c : test de sensibilité de la part AÉROSOLS, 4 sites, 2024.

Scénarios testés (un seul paramètre change à la fois, par rapport à la référence) :
  reference      Ångström 0,45 ; AOD MAIAC tel quel
  angstrom_0.30  Ångström 0,30
  angstrom_0.80  Ångström 0,80
  aod_bas        AOD - (0,05 + 0,15 x AOD)   (incertitude MAIAC sur terre, ordre de grandeur publié)
  aod_haut       AOD + (0,05 + 0,15 x AOD)

Réutilise les fichiers CAMS déjà téléchargés par le script 05b (data/raw/satellite/cams/validation).
Lancer depuis le dossier du projet :  python scripts\\05c_sensibilite.py
Sortie : outputs/tables/sensibilite_aerosols_2024.csv
"""
import io
from pathlib import Path
import pandas as pd
import pvlib
import ee

PROJECT = "votre-projet-earth-engine"
YEAR = 2024
SITES = {
    "Tanger (littoral atlantique)": (35.77, -5.80),
    "Al Hoceima (littoral méditerranéen)": (35.25, -3.93),
    "Chefchaouen (montagne du Rif)": (35.17, -5.27),
    "Ksar El Kébir (plaine intérieure)": (35.00, -5.90),
}
SCENARIOS = {
    "reference":     {"angstrom": 0.45, "aod": lambda a: a},
    "angstrom_0.30": {"angstrom": 0.30, "aod": lambda a: a},
    "angstrom_0.80": {"angstrom": 0.80, "aod": lambda a: a},
    "aod_bas":       {"angstrom": 0.45, "aod": lambda a: max(a - (0.05 + 0.15 * a), 0.0)},
    "aod_haut":      {"angstrom": 0.45, "aod": lambda a: a + (0.05 + 0.15 * a)},
}
RAW = Path("data/raw/satellite/cams/validation")
OUT = Path("outputs/tables")
OUT.mkdir(parents=True, exist_ok=True)


def get_cams(name):
    """CAMS mensuel (kWh/m²) depuis le fichier téléchargé par le script 05b."""
    path = RAW / f"{name.split()[0]}_{YEAR}.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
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
    """AOD 550 et vapeur d'eau mensuels MAIAC (cercle de 5 km), mois manquants interpolés."""
    ee.Initialize(project=PROJECT)
    col = ee.ImageCollection("MODIS/061/MCD19A2_GRANULES").select(["Optical_Depth_055", "Column_WV"])
    zone = ee.Geometry.Point([lon, lat]).buffer(5000)
    imgs = []
    for mth in range(1, 13):
        start = ee.Date.fromYMD(YEAR, mth, 1)
        mean = col.filterDate(start, start.advance(1, "month")).mean()
        imgs += [mean.select("Optical_Depth_055").multiply(0.001).rename(f"aod_{mth}"),
                 mean.select("Column_WV").multiply(0.001).rename(f"wv_{mth}")]
    p = ee.Image.cat(imgs).reduceRegion(ee.Reducer.mean(), zone, 1000, maxPixels=1e9).getInfo()
    a = pd.DataFrame([{"mois": m, "aod550": p.get(f"aod_{m}"), "wv_cm": p.get(f"wv_{m}")} for m in range(1, 13)])
    for c in ("aod550", "wv_cm"):
        a[c] = pd.to_numeric(a[c], errors="coerce").interpolate(limit_direction="both")
    return a


def transmissions(lat, lon, alt, month, aod550, wv_cm, angstrom):
    """Transmission mensuelle des aérosols selon Bird et Solis."""
    ndays = pd.Period(f"{YEAR}-{month}").days_in_month
    times = pd.date_range(f"{YEAR}-{month:02d}-01", f"{YEAR}-{month:02d}-{ndays} 23:50", freq="10min", tz="UTC")
    sol = pvlib.solarposition.get_solarposition(times, lat, lon, altitude=alt)
    day = sol["apparent_elevation"] > 0
    elev = sol["apparent_elevation"].clip(lower=0)
    pres = pvlib.atmosphere.alt2pres(alt)
    pw = max(wv_cm, 0.2)
    tau = lambda wl: aod550 * (wl / 550) ** (-angstrom)
    integ = lambda s: s.where(day, 0).fillna(0).sum()
    zen = sol["apparent_zenith"].where(day, 89.9)
    am = pvlib.atmosphere.get_relative_airmass(zen)
    bird = lambda a380, a500: integ(pvlib.clearsky.bird(zen, am, a380, a500, pw, pressure=pres)["ghi"])
    solis = lambda a700: integ(pvlib.clearsky.simplified_solis(elev, aod700=a700, precipitable_water=pw, pressure=pres)["ghi"])
    return bird(tau(380), tau(500)) / bird(0.0, 0.0), solis(tau(700)) / solis(0.0)


rows = []
for name, (lat, lon) in SITES.items():
    print(f"{name} ...")
    m, alt = get_cams(name)
    m = m.merge(get_aod(lat, lon), on="mois")
    for scen, cfg in SCENARIOS.items():
        g0_b = g0_s = cs = ghi = 0.0
        for r in m.itertuples():
            t_b, t_s = transmissions(lat, lon, alt, r.mois, cfg["aod"](r.aod550), r.wv_cm, cfg["angstrom"])
            g0_b += r.cs / t_b
            g0_s += r.cs / t_s
            cs += r.cs
            ghi += r.ghi
        rows.append({
            "site": name, "scenario": scen,
            "perte_aer_bird_pct": 100 * (g0_b - cs) / g0_b,
            "perte_aer_solis_pct": 100 * (g0_s - cs) / g0_s,
            "perte_nuages_pct": 100 * (cs - ghi) / g0_b,
        })

df = pd.DataFrame(rows).round(2)
df.to_csv(OUT / f"sensibilite_aerosols_{YEAR}.csv", index=False)

print("\n=== Part aérosols (Bird), en % du rayonnement annuel ===")
print(df.pivot(index="site", columns="scenario", values="perte_aer_bird_pct")[list(SCENARIOS)].to_string())
print("\n=== Part aérosols (Solis, borne haute) ===")
print(df.pivot(index="site", columns="scenario", values="perte_aer_solis_pct")[list(SCENARIOS)].to_string())
lo, hi = df.perte_aer_bird_pct.min(), df.perte_aer_solis_pct.max()
print(f"\nFourchette globale part aérosols, tous sites et scénarios : {lo:.1f} % à {hi:.1f} %")
print(f"Tableau : {OUT / f'sensibilite_aerosols_{YEAR}.csv'}")
