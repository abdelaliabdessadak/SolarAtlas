"""
SolarAtlas – Étape 2 (version rapide) : CAMS pour chaque commune, UNE requête pour 2015-2024
(au lieu d'une par an), 3 requêtes en parallèle.

Le fichier reçu est ensuite découpé en un fichier par année (<code>_<année>.csv), exactement comme
le script 02 : les scripts 03 et 05 restent inchangés. Les communes dont les 10 années sont déjà
présentes (téléchargées par le script 02) sont sautées.

Prérequis : data/processed/communes_points.csv (créé par le script 02 au démarrage).
Lancer depuis le dossier du projet :  python scripts\\02b_download_cams_rapide.py
Relançable à tout moment.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import pandas as pd
import cdsapi

POINTS = Path("data/processed/communes_points.csv")
OUT = Path("data/raw/satellite/cams/communes")
YEARS = list(range(2015, 2025))
WORKERS = 3
PAUSE_QUOTA = 30 * 60      # si le quota quotidien CAMS est atteint : attendre 30 min puis réessayer
OUT.mkdir(parents=True, exist_ok=True)


def deja_fait(code):
    return all((OUT / f"{code}_{y}.csv").exists() and (OUT / f"{code}_{y}.csv").stat().st_size > 0 for y in YEARS)


def decouper(fichier, code):
    """Découpe le CSV 2015-2024 en un fichier par année (en-têtes '#' recopiés dans chacun)."""
    lines = fichier.read_text(encoding="utf-8").splitlines()
    entete = [l for l in lines if l.startswith("#")]
    donnees = [l for l in lines if l.strip() and not l.startswith("#")]
    for y in YEARS:
        rows = [l for l in donnees if l.startswith(str(y))]
        (OUT / f"{code}_{y}.csv").write_text("\n".join(entete + rows) + "\n", encoding="utf-8")


def telecharger(p):
    code = str(p.code)
    if deja_fait(code):
        return code, "déjà fait"
    tmp = OUT / f"{code}_2015-2024.tmp"
    req = {
        "sky_type": "observed_cloud",
        "location": {"longitude": float(p.lon), "latitude": float(p.lat)},
        "altitude": ["-999"],
        "date": [f"{YEARS[0]}-01-01/{YEARS[-1]}-12-31"],
        "time_step": "1day",
        "time_reference": "universal_time",
        "data_format": "csv",
    }
    erreurs = 0
    while erreurs < 3:
        try:
            cdsapi.Client(quiet=True).retrieve("cams-solar-radiation-timeseries", req).download(str(tmp))
            decouper(tmp, code)
            tmp.unlink()
            return code, "OK"
        except Exception as e:
            err = e
            if "400" in str(e):            # quota quotidien atteint : on patiente, sans compter d'erreur
                print(f"   {code} : quota quotidien atteint, nouvel essai dans {PAUSE_QUOTA // 60} min "
                      f"({time.strftime('%H:%M')})", flush=True)
                time.sleep(PAUSE_QUOTA)
            else:
                erreurs += 1
                time.sleep(30)
    return code, f"ÉCHEC : {err}"


points = pd.read_csv(POINTS, dtype={"code": str})
a_faire = [p for p in points.itertuples() if not deja_fait(p.code)]
print(f"{len(points) - len(a_faire)} communes déjà complètes, {len(a_faire)} à télécharger")

t0 = time.time()
with ThreadPoolExecutor(WORKERS) as ex:
    futs = [ex.submit(telecharger, p) for p in a_faire]
    for i, f in enumerate(as_completed(futs), 1):
        code, statut = f.result()
        print(f"[{i}/{len(a_faire)}] {code} {statut}   ({(time.time() - t0) / 60:.0f} min)")

manquants = [c for c in points.code if not deja_fait(c)]
print("Terminé." if not manquants else f"{len(manquants)} communes incomplètes : relancer le script.")
