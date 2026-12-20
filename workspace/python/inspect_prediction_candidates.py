
from pathlib import Path
import pandas as pd
import geopandas as gpd
import joblib

ROOT = Path(__file__).resolve().parents[2]

model = joblib.load(ROOT / "outputs/models/xgboost_model.joblib")
data = pd.read_csv(ROOT / "outputs/models/model_dataset_enriched.csv")
points = gpd.read_file(ROOT / "outputs/gis/value_points_matched.gpkg")
parcels = gpd.read_file(ROOT / "outputs/gis/parcel_boundaries.gpkg")

features = list(model.feature_names_in_)

print("MODEL FEATURES:", len(features))
print(features)

print("\nDUPLICATE LISTING IDs:", data.listing_id.duplicated().sum())
print("DUPLICATE PARCEL MATCHES:", points.listing_id.duplicated().sum())

print("\nMATCHED POINTS:", len(points))
print("UNIQUE MATCHED LISTINGS:", points.listing_id.nunique())

print("\nFEATURE MISSINGNESS:")
for col in features:
    if col not in data.columns:
        print(col, "COLUMN MISSING")
    else:
        print(col, "missing =", data[col].isna().sum())

matched_ids = set(points.listing_id.astype(str))
data_ids = set(data.listing_id.astype(str))

print("\nMATCHED IDS IN MODEL DATA:", len(matched_ids & data_ids))
print("MATCHED IDS NOT IN MODEL DATA:", len(matched_ids - data_ids))

print("\nPARCEL INVALID COUNT:", (~parcels.geometry.is_valid).sum())
print("\nAUDIT COMPLETE")
