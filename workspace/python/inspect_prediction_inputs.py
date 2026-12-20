
from pathlib import Path
import geopandas as gpd
import pandas as pd
import joblib

ROOT = Path(__file__).resolve().parents[2]

files = {
    "Parcels": ROOT / "outputs/gis/parcel_boundaries.gpkg",
    "Value points": ROOT / "outputs/gis/value_points.gpkg",
    "Environmental dataset": ROOT / "outputs/models/model_dataset_with_environmental_features.csv",
    "Baseline model": ROOT / "outputs/models/xgboost_model.joblib",
    "Environmental model": ROOT / "outputs/models/environmental/xgboost_environmental.joblib",
}

print("\n========== NEXUS GIS PREDICTION AUDIT ==========\n")

for name, path in files.items():
    print(f"\n--- {name} ---")
    print("Path:", path)
    print("Exists:", path.exists())

    if not path.exists():
        continue

    if path.suffix == ".gpkg":
        gdf = gpd.read_file(path)
        print("Rows:", len(gdf))
        print("CRS:", gdf.crs)
        print("Geometry:", gdf.geom_type.value_counts().to_dict())
        print("Columns:", list(gdf.columns))

    elif path.suffix == ".csv":
        df = pd.read_csv(path)
        print("Shape:", df.shape)
        print("Columns:", list(df.columns))

    elif path.suffix == ".joblib":
        model = joblib.load(path)
        print("Model type:", type(model).__name__)
        if hasattr(model, "feature_names_in_"):
            print("Expected features:", list(model.feature_names_in_))
        elif hasattr(model, "named_steps"):
            print("Pipeline steps:", list(model.named_steps.keys()))
            for step_name, step in model.named_steps.items():
                if hasattr(step, "feature_names_in_"):
                    print(f"{step_name} features:", list(step.feature_names_in_))

print("\n========== AUDIT COMPLETED ==========")
