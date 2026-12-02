"""
SolarAtlas – Étape 3 : moyennes par commune à partir des fichiers CAMS.

Entrée : data/raw/satellite/cams/communes/<code>_<année>.csv
Sortie : data/processed/cams_communes_moyennes.csv  (une ligne par commune)

Colonnes produites (moyennes annuelles 2015-2024) :
  ghi_kwh_m2_an          rayonnement réel reçu (kWh/m²/an)
  clearsky_ghi_kwh_m2_an rayonnement en ciel clair CAMS/McClear (kWh/m²/an)
  perte_nuages_pct       perte due aux nuages = 1 - GHI / ciel clair
                         (le ciel clair McClear inclut déjà les aérosols :
                          la part aérosols se calcule à part, avec l'AOD)
  fiabilite_moy          proportion moyenne de données fiables (0-1)
  n_annees               nombre d'années disponibles

Lancer depuis le dossier du projet :  python scripts\\03_aggregate_cams.py
"""
from pathlib import Path
import io
import pandas as pd

IN = Path("data/raw/satellite/cams/communes")
OUT = Path("data/processed/cams_communes_moyennes.csv")


def read_cams(path):
    """Lit un CSV CAMS : la ligne d'en-tête est la dernière ligne commençant par '#'."""
    lines = path.read_text(encoding="utf-8").splitlines()
    header_idx = max(i for i, l in enumerate(lines) if l.startswith("#"))
    header = lines[header_idx].lstrip("#").strip()
    sep = ";" if ";" in header else "\t"
    body = "\n".join([header] + lines[header_idx + 1:])
    df = pd.read_csv(io.StringIO(body), sep=sep)
    df.columns = [c.strip() for c in df.columns]
    return df


rows = []
for f in sorted(IN.glob("*_*.csv")):
    code, year = f.stem.rsplit("_", 1)
    d = read_cams(f)
    rows.append({
        "code": code,
        "annee": int(year),
        "ghi": d["GHI"].sum() / 1000,                     # kWh/m² sur l'année
        "clearsky_ghi": d["Clear sky GHI"].sum() / 1000,
        "fiabilite": d["Reliability"].mean(),
    })

annuel = pd.DataFrame(rows)
res = annuel.groupby("code").agg(
    ghi_kwh_m2_an=("ghi", "mean"),
    clearsky_ghi_kwh_m2_an=("clearsky_ghi", "mean"),
    fiabilite_moy=("fiabilite", "mean"),
    n_annees=("annee", "nunique"),
).reset_index()
res["perte_nuages_pct"] = 100 * (1 - res.ghi_kwh_m2_an / res.clearsky_ghi_kwh_m2_an)
res = res.round(2)
OUT.parent.mkdir(parents=True, exist_ok=True)
res.to_csv(OUT, index=False)
print(res.describe())
print(f"\n{len(res)} communes -> {OUT}")
