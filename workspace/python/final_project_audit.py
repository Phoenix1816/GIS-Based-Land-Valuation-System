from pathlib import Path
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = ROOT / "outputs"

checks = {
    "Value points": OUTPUTS / "gis/value_points.gpkg",
    "Parcel boundaries": OUTPUTS / "gis/parcel_boundaries.gpkg",
    "Matched points": OUTPUTS / "gis/value_points_matched.gpkg",
    "Model dataset": OUTPUTS / "models/model_dataset_enriched.csv",
    "Model comparison": OUTPUTS / "models/model_comparison.csv",
    "XGBoost predictions": OUTPUTS / "models/xgboost_predictions.csv",
    "SHAP importance": OUTPUTS / "models/shap_feature_importance.csv",
    "Global Moran": OUTPUTS / "statistics/global_morans_i.csv",
    "LISA results": OUTPUTS / "statistics/lisa_results.gpkg",
    "LISA map": OUTPUTS / "statistics/lisa_cluster_map.png",
    "SHAP plot": OUTPUTS / "maps/shap_feature_importance.png",
    "Actual vs predicted": OUTPUTS / "maps/xgboost_actual_vs_predicted.png",
    "Residual plot": OUTPUTS / "maps/xgboost_residual_plot.png",
}

print("=" * 60)
print("GIS PROJECT FINAL OUTPUT AUDIT")
print("=" * 60)

for name, path in checks.items():
    status = "OK" if path.exists() else "MISSING"
    print(f"{status:8} | {name}")

print("\n--- DATA COUNTS ---")

for filename, layer in [
    ("value_points.gpkg", "value_points"),
    ("parcel_boundaries.gpkg", "parcel_boundaries"),
    ("value_points_matched.gpkg", None),
]:
    path = OUTPUTS / "gis" / filename
    if path.exists():
        data = gpd.read_file(path, layer=layer) if layer else gpd.read_file(path)
        print(f"{filename}: {len(data)} records | CRS: {data.crs}")

dataset = OUTPUTS / "models/model_dataset_enriched.csv"
if dataset.exists():
    df = pd.read_csv(dataset)
    print(f"\nModel dataset: {len(df)} records")
    print(f"Unique listing IDs: {df['listing_id'].nunique()}")

comparison = OUTPUTS / "models/model_comparison.csv"
if comparison.exists():
    print("\n--- MODEL PERFORMANCE ---")
    print(pd.read_csv(comparison).to_string(index=False))

print("\nAUDIT COMPLETED")