from pathlib import Path
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[2]

files = {
    "value_points": ROOT / "outputs/gis/value_points.gpkg",
    "predictions": ROOT / "outputs/models/xgboost_predictions.csv",
}

gdf = gpd.read_file(files["value_points"], layer="value_points")
pred = pd.read_csv(files["predictions"])

print("\n--- VALUE POINTS ---")
print("Columns:", gdf.columns.tolist())
print("Rows:", len(gdf))

print("\n--- XGBOOST PREDICTIONS ---")
print("Columns:", pred.columns.tolist())
print("Rows:", len(pred))

print("\n--- PREDICTION SAMPLE ---")
print(pred.head(3).to_string(index=False))