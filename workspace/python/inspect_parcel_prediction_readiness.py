
from pathlib import Path
import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

parcel_path = ROOT / "outputs/gis/parcel_boundaries.gpkg"
points_path = ROOT / "outputs/gis/value_points_matched.gpkg"
dataset_path = ROOT / "outputs/models/model_dataset_enriched.csv"

parcels = gpd.read_file(parcel_path)
points = gpd.read_file(points_path)
dataset = pd.read_csv(dataset_path)

print("\n========== PARCEL READINESS AUDIT ==========")

print("\n1. PARCEL ATTRIBUTES")
for col in parcels.columns:
    if col != "geometry":
        print(f"\n{col}")
        print("Unique:", parcels[col].nunique(dropna=True))
        print("Missing:", parcels[col].isna().sum())
        print("Samples:", parcels[col].dropna().astype(str).unique()[:8])

print("\n2. MATCHED POINTS")
print("Rows:", len(points))
print("Columns:", list(points.columns))

print("\n3. MODEL DATA CATEGORICAL COVERAGE")
categorical = [
    "zoning_status",
    "property_type",
    "title_deed",
    "neighborhood",
    "parcel_nitelik",
    "match_type",
    "has_parcel_match",
    "has_cadastral_record"
]

for col in categorical:
    if col in dataset.columns:
        print(f"\n{col}")
        print(dataset[col].value_counts(dropna=False).head(12))

print("\n4. PARCEL GEOMETRY QUALITY")
print("Valid:", parcels.geometry.is_valid.sum())
print("Invalid:", (~parcels.geometry.is_valid).sum())
print("Empty:", parcels.geometry.is_empty.sum())
print("CRS:", parcels.crs)

print("\n========== AUDIT COMPLETE ==========")
