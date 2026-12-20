from pathlib import Path
import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

POINTS = ROOT / "outputs/gis/value_points.gpkg"
OSM = ROOT / "outputs/features/osm_accessibility_features.csv"

OUTPUT = ROOT / "outputs/gis/value_points_with_osm_numeric.gpkg"

print("[1/5] Reading original files...")
points = gpd.read_file(POINTS)
osm = pd.read_csv(OSM)

print("[2/5] Validating IDs...")
assert points["listing_id"].is_unique
assert osm["listing_id"].is_unique
assert set(points["listing_id"]) == set(osm["listing_id"])

print("[3/5] Merging...")
result = points.merge(
    osm,
    on="listing_id",
    how="left",
    validate="one_to_one"
)

osm_columns = [c for c in osm.columns if c != "listing_id"]

for col in osm_columns:
    result[col] = pd.to_numeric(result[col], errors="raise").astype("float64")

print("[4/5] Checking result...")
assert len(result) == 157
assert result[osm_columns].notna().all().all()

print("[5/5] Writing new GeoPackage...")
assert not OUTPUT.exists(), f"Output already exists: {OUTPUT}"

result.to_file(
    OUTPUT,
    layer="value_points_with_osm_numeric",
    driver="GPKG",
    index=False
)

print("\nSUCCESS!")
print("Output:", OUTPUT)
print("Records:", len(result))
print("CRS:", result.crs)
print("OSM fields:", len(osm_columns))
print("Data types:")
print(result[osm_columns].dtypes)
