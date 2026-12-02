"""
SolarAtlas – Étape 5 (v2) : décomposition des pertes de rayonnement en part NUAGES et part AÉROSOLS,
pour chaque commune, 2015-2024. Méthode validée sur 4 sites (script 05b).

Trois niveaux de rayonnement global horizontal (GHI) :
  1. Ciel clair SANS aérosols  : CAMS McClear corrigé de la transmission des aérosols
  2. Ciel clair AVEC aérosols  : 'Clear sky GHI' de CAMS (McClear)
  3. Ciel réel                 : 'GHI' de CAMS
  perte aérosols = 1 - 2,   perte nuages = 2 - 3,   perte totale = 1 - 3

Transmission des aérosols T = modèle(AOD réel) / modèle(AOD = 0), intégrée sur chaque mois (pas de 10 min) :
  - modèle BIRD  : estimation principale (écart moyen à McClear < 2 % sur les 4 sites de validation)
  - modèle SOLIS : borne haute (surestime l'effet des aérosols)
  Entrées mensuelles MAIAC : AOD 550 nm, vapeur d'eau. Exposant d'Ångström régional fixe = 0,45
  (MAIAC ne le fournit qu'au-dessus de la mer).

Deux modes :
  python scripts\\05_decomposition_pertes.py --test   -> Tanger, janvier 2024
  python scripts\\05_decomposition_pertes.py          -> toutes les communes (sorties des scripts 02 et 04)

Sorties (mode complet) :
  data/processed/pertes_communes_mensuel.csv
  data/processed/pertes_communes_moyennes.csv   une ligne par commune (moyennes 2015-2024)
"""
import sys
import io
from pathlib import Path
import numpy as np
import pandas as pd
import pvlib

ANGSTROM_REGIONAL = 0.45
CAMS_DIR = Path("data/raw/satellite/cams/communes")
POINTS = Path("data/processed/communes_points.csv")
AOD = Path("data/processed/aod_communes_mensuel.csv")
OUT = Path("data/processed")


def read_cams(path):
    """Lit un CSV CAMS ; renvoie (tableau journalier, altitude en m)."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    alt = next((float(l.split(":")[1].split()[0]) for l in lines if l.startswith("# Altitude")), 0.0)
    h = max(i for i, l in enumerate(lines) if l.startswith("#"))
    header = lines[h].lstrip("#").strip()
    df = pd.read_csv(io.StringIO("\n".join([header] + lines[h + 1:])), sep=";" if ";" in header else "\t")
    df.columns = [c.strip() for c in df.columns]
    df["date"] = pd.to_datetime(df["Observation period"].str.slice(0, 10))
    return df, alt


def transmissions(lat, lon, alt, year, month, aod550, wv_cm, angstrom=ANGSTROM_REGIONAL):
    """Transmission mensuelle des aérosols (avec / sans aérosols) selon Bird et Solis."""
    ndays = pd.Period(f"{year}-{month}").days_in_month
    times = pd.date_range(f"{year}-{month:02d}-01", f"{year}-{month:02d}-{ndays} 23:50", freq="10min", tz="UTC")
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


def decompose(cams, lat, lon, alt, aod_month, clim=None):
    """cams : journalier CAMS ; aod_month : DataFrame (annee, mois, aod550, wv_cm) ;
    clim : moyennes régionales par mois (dernier recours si une commune n'a aucune donnée)."""
    cams = cams.copy()
    cams["annee"], cams["mois"] = cams.date.dt.year, cams.date.dt.month
    m = (cams.groupby(["annee", "mois"])
         .agg(ghi=("GHI", "sum"), cs=("Clear sky GHI", "sum"), fiabilite=("Reliability", "mean"))
         .reset_index())
    m[["ghi", "cs"]] /= 1000                                    # Wh/m² -> kWh/m²
    cols = [c for c in ("annee", "mois", "aod550", "wv_cm") if c in aod_month.columns]
    m = m.merge(aod_month[cols], on=["annee", "mois"], how="left").sort_values(["annee", "mois"])
    for c in ("aod550", "wv_cm"):                               # mois sans donnée MAIAC : comblés et signalés
        m[c] = pd.to_numeric(m[c], errors="coerce")
    m["donnee_comblee"] = m[["aod550", "wv_cm"]].isna().any(axis=1)
    for c in ("aod550", "wv_cm"):
        m[c] = m[c].interpolate(limit_direction="both")
        if clim is not None and m[c].isna().any():
            m[c] = m[c].fillna(m.mois.map(clim[c]))
    t = [transmissions(lat, lon, alt, r.annee, r.mois, r.aod550, r.wv_cm) for r in m.itertuples()]
    m["t_aer_bird"], m["t_aer_solis"] = zip(*t)
    m["sans_aer"] = m.cs / m.t_aer_bird                         # niveau 1 (estimation principale)
    m["sans_aer_haut"] = m.cs / m.t_aer_solis                   # niveau 1 (borne haute)
    m["perte_aer_pct"] = 100 * (m.sans_aer - m.cs) / m.sans_aer
    m["perte_aer_haut_pct"] = 100 * (m.sans_aer_haut - m.cs) / m.sans_aer_haut
    m["perte_nuages_pct"] = 100 * (m.cs - m.ghi) / m.sans_aer
    m["perte_totale_pct"] = 100 * (m.sans_aer - m.ghi) / m.sans_aer
    return m


def summarize(m):
    s = m[["sans_aer", "sans_aer_haut", "cs", "ghi"]].sum()
    n = m.annee.nunique()
    return {
        "ghi_reel_kwh_m2_an": s.ghi / n,
        "ghi_ciel_clair_kwh_m2_an": s.cs / n,
        "ghi_sans_aer_kwh_m2_an": s.sans_aer / n,
        "perte_aer_pct": 100 * (s.sans_aer - s.cs) / s.sans_aer,
        "perte_aer_borne_haute_pct": 100 * (s.sans_aer_haut - s.cs) / s.sans_aer_haut,
        "perte_nuages_pct": 100 * (s.cs - s.ghi) / s.sans_aer,
        "perte_totale_pct": 100 * (s.sans_aer - s.ghi) / s.sans_aer,
        "mois_combles": int(m.donnee_comblee.sum()),
        "n_annees": n,
    }


# ---------- Mode test : Tanger, janvier 2024 ----------
if "--test" in sys.argv:
    cams, alt = read_cams("data/raw/satellite/cams/test_tanger_2024-01.csv")
    aod = pd.DataFrame([{"annee": 2024, "mois": 1, "aod550": 0.085, "wv_cm": 0.839}])
    m = decompose(cams, 35.77, -5.80, alt, aod)
    cols = ["annee", "mois", "sans_aer", "cs", "ghi", "perte_aer_pct", "perte_aer_haut_pct",
            "perte_nuages_pct", "perte_totale_pct"]
    print(m[cols].round(2).to_string(index=False))
    sys.exit(0)


# ---------- Mode complet : toutes les communes ----------
points = pd.read_csv(POINTS, dtype={"code": str})
aod_all = pd.read_csv(AOD, dtype={"code": str})
clim = aod_all.groupby("mois")[["aod550", "wv_cm"]].mean()     # moyennes régionales par mois
mensuel, resume = [], []
for i, p in enumerate(points.itertuples(), 1):
    files = sorted(CAMS_DIR.glob(f"{p.code}_*.csv"))
    if not files:
        print(f"[{i}/{len(points)}] {p.code} : aucun fichier CAMS, commune ignorée")
        continue
    parts = [read_cams(f) for f in files]
    cams = pd.concat([d for d, _ in parts])
    alt = parts[0][1]
    m = decompose(cams, p.lat, p.lon, alt, aod_all[aod_all.code == p.code], clim)
    m.insert(0, "code", p.code)
    mensuel.append(m)
    resume.append({"code": p.code, "altitude_m": alt, **summarize(m)})
    print(f"[{i}/{len(points)}] {p.code} OK")

OUT.mkdir(parents=True, exist_ok=True)
pd.concat(mensuel).round(4).to_csv(OUT / "pertes_communes_mensuel.csv", index=False)
res = pd.DataFrame(resume).round(2)
res.to_csv(OUT / "pertes_communes_moyennes.csv", index=False)
print(res.describe())
print(f"\n{len(res)} communes -> {OUT / 'pertes_communes_moyennes.csv'}")
