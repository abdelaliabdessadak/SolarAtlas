import pandas as pd
import geopandas as gpd
d = pd.read_csv("data/processed/aod_communes_moyennes.csv", dtype={"code": str})
n = gpd.read_file("data/raw/sig/communes_TTA.geojson")
d = d.merge(n[["code", "commune", "province"]], on="code", how="left")
print(d.sort_values("aod550", ascending=False).head(5).to_string(index=False))