"""
SolarAtlas – Étape 6 : indice de priorité solaire par commune, test de robustesse, typologie
et cartes.

Entrées :
  data/processed/pertes_communes_moyennes.csv        (script 05)
  data/raw/hcp/solaratlas_communes_TTA_RGPH2024.csv  (indicateurs HCP, RGPH 2024)
  data/raw/sig/communes_TTA.geojson                  (limites, colonne 'code')

Méthode (démarche OCDE/JRC des indicateurs composites) :
  1. Normalisation min-max de chaque indicateur sur les 146 communes (0 = plus faible, 1 = plus fort)
  2. Sous-indice BESOINS = 35 % sans eau courante + 25 % part rurale + 20 % bois de cuisson
                           + 20 % distance à la route goudronnée
  3. Sous-indice SOLAIRE = rayonnement réel reçu (GHI, kWh/m²/an)
  4. INDICE DE PRIORITÉ  = 30 % solaire + 70 % besoins
  5. Robustesse : 10 000 jeux de poids tirés au hasard (loi de Dirichlet) ;
     pour chaque commune, fréquence d'apparition dans le top 20
  6. Typologie des pertes -> levier technique recommandé :
     aérosols > moyenne + 0,5 pt -> nettoyage renforcé ; nuages > moyenne + 1 pt -> stockage renforcé

Lancer depuis le dossier du projet :  python scripts\\06_indice_priorite.py
Sorties : outputs/tables/indice_priorite_communes.csv
          outputs/maps/*.png  et  outputs/maps/solaratlas_carte_interactive.html
"""
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

PERTES = Path("data/processed/pertes_communes_moyennes.csv")
HCP = Path("data/raw/hcp/solaratlas_communes_TTA_RGPH2024.csv")
GEO = Path("data/raw/sig/communes_TTA.geojson")
TAB, MAPS = Path("outputs/tables"), Path("outputs/maps")
for d in (TAB, MAPS):
    d.mkdir(parents=True, exist_ok=True)

W_SOLAIRE, W_BESOINS = 0.30, 0.70
W_B = {"sans_eau_pct": 0.35, "part_rurale_pct": 0.25, "bois_energie_cuisson_pct": 0.20, "distance_route_km": 0.20}
TOP_N, N_TIRAGES, SEED = 20, 10_000, 42

# ---------- 1. Assemblage ----------
geo = gpd.read_file(GEO)[["code", "commune", "province", "geom_source", "geometry"]]
geo["code"] = geo["code"].astype(str)
hcp = pd.read_csv(HCP, dtype={"code": str})
per = pd.read_csv(PERTES, dtype={"code": str})
df = geo.merge(hcp.drop(columns=["commune", "province"]), on="code", how="left").merge(per, on="code", how="left")
manque = df[df.ghi_reel_kwh_m2_an.isna()].commune.tolist()
if manque:
    print(f"ATTENTION : pas de résultat satellite pour {len(manque)} communes : {manque}")

df["sans_eau_pct"] = 100 - df.eau_courante_pct
# HCP « … » (n'a pas lieu de figurer, communes urbaines) : distance à la route nulle
df["distance_route_km"] = pd.to_numeric(df.distance_route_goudronnee_km, errors="coerce").fillna(0)
df["part_rurale_pct"] = pd.to_numeric(df.part_rurale_pct, errors="coerce").fillna(0)


def minmax(s):
    return (s - s.min()) / (s.max() - s.min()) if s.max() > s.min() else s * 0


N = pd.DataFrame({k: minmax(df[k]) for k in W_B})
N["solaire"] = minmax(df.ghi_reel_kwh_m2_an)

# ---------- 2. Indices ----------
df["indice_besoins"] = sum(w * N[k] for k, w in W_B.items())
df["indice_solaire"] = N.solaire
df["indice_priorite"] = W_SOLAIRE * df.indice_solaire + W_BESOINS * df.indice_besoins
df["rang"] = df.indice_priorite.rank(ascending=False, method="min").astype("Int64")

# ---------- 3. Robustesse aux poids ----------
rng = np.random.default_rng(SEED)
cols = list(W_B) + ["solaire"]
M = N[cols].fillna(0).to_numpy()
W = rng.dirichlet(np.ones(len(cols)), N_TIRAGES)           # tous les jeux de poids possibles, au hasard
scores = M @ W.T                                           # (communes x tirages)
rangs = (-scores).argsort(axis=0).argsort(axis=0) + 1
df["freq_top20_pct"] = 100 * (rangs <= TOP_N).mean(axis=1)
df["robustesse"] = pd.cut(df.freq_top20_pct, [-1, 20, 50, 80, 101],
                          labels=["rarement prioritaire", "parfois", "souvent", "toujours prioritaire"])

# ---------- 4. Typologie des pertes -> levier technique ----------
# Seuils ABSOLUS (et non plus quartiles) : un levier n'est recommandé que si l'écart à la moyenne
# régionale est réellement significatif. Aérosols : moyenne + 0,5 point (soit > 2 écarts-types,
# au-delà de l'incertitude de la méthode) ; nuages : moyenne + 1 point.
q_aer = df.perte_aer_pct.mean() + 0.5
q_nua = df.perte_nuages_pct.mean() + 1.0
print(f"Seuils du levier technique : aérosols >= {q_aer:.2f} %, nuages >= {q_nua:.2f} %")
def levier(r):
    a, n = r.perte_aer_pct >= q_aer, r.perte_nuages_pct >= q_nua
    if a and n: return "Nettoyage + stockage renforcés"
    if a: return "Nettoyage renforcé (aérosols)"
    if n: return "Stockage renforcé (nuages)"
    return "Standard"
df["levier_technique"] = df.apply(levier, axis=1)

# ---------- 5. Tableau ----------
out_cols = ["rang", "code", "commune", "province", "indice_priorite", "indice_besoins", "indice_solaire",
            "freq_top20_pct", "robustesse", "levier_technique", "ghi_reel_kwh_m2_an", "perte_aer_pct",
            "perte_aer_borne_haute_pct", "perte_nuages_pct", "sans_eau_pct", "part_rurale_pct",
            "bois_energie_cuisson_pct", "distance_route_km", "pop_municipale", "geom_source"]
tab = df[out_cols].sort_values("rang").round(3)
tab.to_csv(TAB / "indice_priorite_communes.csv", index=False, encoding="utf-8-sig")

# ---------- 6. Cartes ----------
def carte(col, titre, fichier, cmap="YlOrRd", legend_label="", categorical=False, colors=None):
    fig, ax = plt.subplots(figsize=(8, 6.5))
    if categorical:
        cats = list(colors)
        for c in cats:
            df[df[col] == c].plot(ax=ax, color=colors[c], edgecolor="white", linewidth=0.3)
        ax.legend(handles=[Patch(color=colors[c], label=c) for c in cats], loc="lower right", fontsize=7)
    else:
        df.plot(column=col, ax=ax, cmap=cmap, edgecolor="white", linewidth=0.3, legend=True,
                legend_kwds={"label": legend_label, "shrink": 0.6}, missing_kwds={"color": "lightgrey"})
    ax.set_title(titre, fontsize=10)
    ax.set_axis_off()
    fig.savefig(MAPS / fichier, dpi=200, bbox_inches="tight")
    plt.close(fig)

carte("ghi_reel_kwh_m2_an", "Rayonnement solaire réellement reçu (moyenne 2015-2024)", "01_rayonnement_reel.png",
      "YlOrRd", "kWh/m²/an")

fig, axes = plt.subplots(1, 2, figsize=(14, 6))
for ax, (c, t) in zip(axes, [("perte_nuages_pct", "Perte due aux NUAGES"), ("perte_aer_pct", "Perte due aux AÉROSOLS")]):
    df.plot(column=c, ax=ax, cmap="Blues" if "nuages" in c else "Oranges", edgecolor="white", linewidth=0.3,
            legend=True, legend_kwds={"label": "% du rayonnement", "shrink": 0.6})
    ax.set_title(t, fontsize=10)
    ax.set_axis_off()
fig.suptitle("Ce que l'atmosphère retire au soleil, commune par commune (2015-2024)", fontsize=11)
fig.savefig(MAPS / "02_pertes_nuages_aerosols.png", dpi=200, bbox_inches="tight")
plt.close(fig)

carte("indice_priorite", f"Indice de priorité solaire (30 % solaire, 70 % besoins)",
      "03_indice_priorite.png", "RdYlGn_r", "indice (0-1)")

carte("robustesse", f"Robustesse : fréquence dans le top {TOP_N} sur {N_TIRAGES:,} jeux de poids".replace(",", " "),
      "04_robustesse.png", categorical=True,
      colors={"toujours prioritaire": "#b2182b", "souvent": "#ef8a62", "parfois": "#fddbc7", "rarement prioritaire": "#e0e0e0"})

carte("levier_technique", "Levier technique recommandé selon la composition des pertes", "05_levier_technique.png",
      categorical=True, colors={"Nettoyage + stockage renforcés": "#5e3c99", "Nettoyage renforcé (aérosols)": "#e66101",
                                "Stockage renforcé (nuages)": "#2b83ba", "Standard": "#e0e0e0"})

# ---------- 7. Carte interactive (pour la démo) ----------
try:
    import folium
    # Fond de carte Esri (les tuiles OpenStreetMap refusent les fichiers ouverts en local : erreur 403)
    m = folium.Map(location=[35.2, -5.2], zoom_start=8, tiles=None)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Fond de carte © Esri", name="Fond gris clair").add_to(m)
    g = df.copy()
    g["geometry"] = g.geometry.simplify(0.002)
    show = ["commune", "province", "rang", "indice_priorite", "robustesse", "levier_technique",
            "ghi_reel_kwh_m2_an", "perte_nuages_pct", "perte_aer_pct", "sans_eau_pct", "pop_municipale"]
    for c in show:
        if g[c].dtype.kind == "f":
            g[c] = g[c].round(2)
    g["robustesse"] = g.robustesse.astype(str)
    folium.Choropleth(geo_data=g[["code", "geometry"]].to_json(), data=g, columns=["code", "indice_priorite"],
                      key_on="feature.properties.code", fill_color="RdYlGn_r", fill_opacity=0.75, line_weight=0.4,
                      legend_name="Indice de priorité solaire").add_to(m)
    folium.GeoJson(g[show + ["geometry"]].to_json(), style_function=lambda f: {"fillOpacity": 0, "weight": 0},
                   tooltip=folium.GeoJsonTooltip(fields=show)).add_to(m)
    m.save(str(MAPS / "solaratlas_carte_interactive.html"))
except ImportError:
    print("folium absent : carte interactive non produite (pip install folium)")

# ---------- 8. Résumé console ----------
print(f"\n=== Top {TOP_N} des communes prioritaires ===")
print(tab.head(TOP_N)[["rang", "commune", "province", "indice_priorite", "freq_top20_pct", "levier_technique"]]
      .to_string(index=False))
print(f"\nCommunes « toujours prioritaires » (>80 % des jeux de poids) : {(df.robustesse == 'toujours prioritaire').sum()}")
print(df.levier_technique.value_counts().to_string())
print(f"\nTableau : {TAB / 'indice_priorite_communes.csv'}\nCartes  : {MAPS}")
