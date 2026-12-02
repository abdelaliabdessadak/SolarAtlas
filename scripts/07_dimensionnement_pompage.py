"""
SolarAtlas – Étape 7 : dimensionnement indicatif du pompage solaire de l'eau potable
pour les communes prioritaires (ordre de grandeur, pas un dimensionnement de projet).

Entrées :
  data/processed/pertes_communes_mensuel.csv        (script 05 : GHI mensuel par commune, 2015-2024)
  data/raw/hcp/solaratlas_communes_TTA_RGPH2024.csv (population, part des logements sans eau courante)
  outputs/tables/indice_priorite_communes.csv       (script 06 : rang, robustesse, levier)

Méthode, pour chaque commune :
  1. Population à desservir = population x part des logements sans eau courante
  2. Besoin en eau V (m3/jour) = population à desservir x dotation (L/hab/jour) / 1000
  3. Énergie hydraulique (kWh/jour) = rho.g.V.H / 3,6e6 = 0,002725 x V x H   (H = hauteur manométrique, m)
  4. Énergie électrique = énergie hydraulique / rendement moto-pompe
  5. Puissance PV (kWc) = énergie électrique / (ensoleillement du MOIS LE MOINS ENSOLEILLÉ x PR)
     ensoleillement en kWh/m2/jour sur plan horizontal (prudent : des panneaux inclinés captent plus l'hiver)
  6. Réservoir = 1 jour de besoin (2 jours si la commune a le levier « stockage renforcé »)

Trois scénarios : bas, central, haut (dotation et hauteur ci-dessous).
Lancer depuis le dossier du projet :  python scripts\\07_dimensionnement_pompage.py
Sortie : outputs/tables/dimensionnement_pompage.csv
"""
from pathlib import Path
import pandas as pd

MENSUEL = Path("data/processed/pertes_communes_mensuel.csv")
HCP = Path("data/raw/hcp/solaratlas_communes_TTA_RGPH2024.csv")
INDICE = Path("outputs/tables/indice_priorite_communes.csv")
OUT = Path("outputs/tables")
OUT.mkdir(parents=True, exist_ok=True)

SCENARIOS = {            # dotation (L/hab/jour), hauteur manométrique totale (m)
    "bas":     (20, 30),
    "central": (20, 60),  # 20 L/hab/j : norme d'alimentation en eau potable rurale au Maroc
    "haut":    (40, 100),
}
RENDEMENT_POMPE = 0.40   # moto-pompe solaire immergée (ordre de grandeur 0,35-0,50)
PR = 0.80                # pertes PV : température, câbles, encrassement
PANNEAU_WC = 400         # puissance d'un panneau courant
SELECTION = "toujours prioritaire"   # communes traitées ; mettre None pour les 146

idx = pd.read_csv(INDICE, dtype={"code": str})
hcp = pd.read_csv(HCP, dtype={"code": str})
men = pd.read_csv(MENSUEL, dtype={"code": str})

# Ensoleillement mensuel moyen 2015-2024 (kWh/m2/jour) et mois le moins ensoleillé
men["jours"] = pd.to_datetime(dict(year=men.annee, month=men.mois, day=1)).dt.days_in_month
men["ghi_jour"] = men.ghi / men.jours
clim = men.groupby(["code", "mois"]).ghi_jour.mean().reset_index()
pire = clim.loc[clim.groupby("code").ghi_jour.idxmin()].rename(columns={"mois": "mois_dim", "ghi_jour": "ghi_jour_dim"})
moy = clim.groupby("code").ghi_jour.mean().rename("ghi_jour_moyen").reset_index()

d = (idx[["code", "rang", "commune", "province", "robustesse", "levier_technique"]]
     .merge(hcp[["code", "pop_municipale", "menages", "eau_courante_pct"]], on="code")
     .merge(pire, on="code").merge(moy, on="code"))
if SELECTION:
    d = d[d.robustesse == SELECTION]
d["pop_sans_eau"] = d.pop_municipale * (100 - d.eau_courante_pct) / 100
d["menages_sans_eau"] = d.menages * (100 - d.eau_courante_pct) / 100

for nom, (dot, h) in SCENARIOS.items():
    v = d.pop_sans_eau * dot / 1000                               # m3/jour
    e_elec = 0.002725 * v * h / RENDEMENT_POMPE                   # kWh/jour
    d[f"eau_m3_j_{nom}"] = v
    d[f"pv_kwc_{nom}"] = e_elec / (d.ghi_jour_dim * PR)
d["panneaux_central"] = (d.pv_kwc_central * 1000 / PANNEAU_WC).apply(lambda x: int(-(-x // 1)))
d["wc_par_menage_central"] = d.pv_kwc_central * 1000 / d.menages_sans_eau
jours_reserve = d.levier_technique.str.contains("Stockage").map({True: 2, False: 1})
d["reservoir_m3_central"] = d.eau_m3_j_central * jours_reserve
d["marge_ete_pct"] = 100 * (d.ghi_jour_moyen / d.ghi_jour_dim - 1)   # surplus moyen par rapport au mois de dimensionnement

cols = ["rang", "code", "commune", "province", "levier_technique", "pop_sans_eau", "menages_sans_eau",
        "mois_dim", "ghi_jour_dim", "ghi_jour_moyen", "eau_m3_j_central", "pv_kwc_bas", "pv_kwc_central",
        "pv_kwc_haut", "panneaux_central", "wc_par_menage_central", "reservoir_m3_central", "marge_ete_pct"]
res = d[cols].sort_values("rang").round(2)
res.to_csv(OUT / "dimensionnement_pompage.csv", index=False, encoding="utf-8-sig")

pd.set_option("display.width", 220)
print(res[["rang", "commune", "pop_sans_eau", "mois_dim", "ghi_jour_dim", "eau_m3_j_central",
           "pv_kwc_bas", "pv_kwc_central", "pv_kwc_haut", "panneaux_central", "reservoir_m3_central"]]
      .round(1).to_string(index=False))
print(f"\nTotal central : {res.eau_m3_j_central.sum():.0f} m3/jour, {res.pv_kwc_central.sum():.0f} kWc, "
      f"{res.panneaux_central.sum()} panneaux de {PANNEAU_WC} Wc")
print(f"Fourchette totale : {res.pv_kwc_bas.sum():.0f} à {res.pv_kwc_haut.sum():.0f} kWc")
print(f"Tableau : {OUT / 'dimensionnement_pompage.csv'}")
