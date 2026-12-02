# Dictionnaire des données SolarAtlas

Toutes les tables par commune utilisent la colonne `code` (code géographique HCP 2024) comme clé de jointure. Unités : kWh/m² pour le rayonnement, % pour les parts et les pertes.

## Données d'entrée (`data/raw`)

| Fichier | Contenu |
| --- | --- |
| `hcp/solaratlas_communes_TTA_RGPH2024.csv` | 146 communes, indicateurs du RGPH 2024 : population municipale et rurale, ménages, électricité (%), eau courante (%), logement rural (%), bois de cuisson (%), distance à la route goudronnée (km), chômage (%), analphabétisme (%) |
| `sig/communes_TTA.geojson` | limites communales GADM 4.1 recodées sur la nomenclature HCP 2024 ; `geom_source` indique l'origine de chaque géométrie |

## Données intermédiaires (`data/processed`)

| Fichier | Colonnes principales |
| --- | --- |
| `communes_points.csv` | `code`, `lat`, `lon` : point représentatif de la commune |
| `cams_communes_moyennes.csv` | `ghi_kwh_m2_an` (rayonnement réel), `clearsky_ghi_kwh_m2_an` (ciel clair), `fiabilite_moy`, `n_annees` |
| `aod_communes_mensuel.csv` | `annee`, `mois`, `aod550` (épaisseur optique des aérosols à 550 nm), `angstrom`, `wv_cm` (vapeur d'eau) |
| `aod_communes_moyennes.csv` | moyennes 2015-2024 des mêmes variables |
| `pertes_communes_mensuel.csv` | par mois : `ghi`, `cs`, `sans_aer` (ciel pur G0), `t_aer_bird`, `perte_aer_pct`, `perte_nuages_pct`, `perte_totale_pct` |
| `pertes_communes_moyennes.csv` | moyennes 2015-2024 : `ghi_reel_kwh_m2_an`, `ghi_ciel_clair_kwh_m2_an`, `ghi_sans_aer_kwh_m2_an`, `perte_aer_pct`, `perte_nuages_pct`, `perte_totale_pct`, `altitude_m` |

## Résultats (`outputs/tables`)

| Fichier | Colonnes principales |
| --- | --- |
| `indice_priorite_communes.csv` | `rang`, `indice_priorite`, `indice_besoins`, `indice_solaire`, `freq_top20_pct` (part des 10 000 jeux de poids où la commune est dans le top 20), `robustesse`, `levier_technique`, rayonnement, pertes et indicateurs de besoin |
| `dimensionnement_pompage.csv` | 9 communes prioritaires : `pop_sans_eau`, `eau_m3_j_central`, `pv_kwc_bas` / `pv_kwc_central` / `pv_kwc_haut`, `panneaux_central`, `reservoir_m3_central`, `marge_ete_pct` |
| `validation_sites_2024.csv` | 4 sites × 12 mois : ciel clair Bird et Solis comparé à CAMS McClear (`ecart_bird_vs_mcclear_pct`, `ecart_solis_vs_mcclear_pct`) |
| `sensibilite_aerosols_2024.csv` | part des aérosols selon l'exposant d'Ångström et l'incertitude de l'AOD |

Définitions : perte aérosols = (G0 − Gcs) / G0 ; perte nuages = (Gcs − G) / G0, où G est le rayonnement réel, Gcs le ciel clair et G0 le ciel pur.
