
from pathlib import Path
from datetime import datetime, timezone
import json

import ee
import geopandas as gpd
import pandas as pd


# --------------------------------------------------
# PATHS AND SETTINGS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]

INPUT_GPKG = ROOT / "outputs" / "gis" / "value_points.gpkg"
OUTPUT_DIR = ROOT / "outputs" / "features"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "sentinel2_features.csv"
OUTPUT_METADATA = OUTPUT_DIR / "gee_metadata.json"

PROJECT_ID = "gis-parcel-valuation"

BUFFER_METERS = 100
START_DATE = "2025-12-19"
END_DATE = "2026-12-19"

# 20 m scale: compatible with Sentinel-2 SWIR bands.
SCALE = 20


# --------------------------------------------------
# EARTH ENGINE INITIALIZATION
# --------------------------------------------------

print("[1/6] Initializing Google Earth Engine...")

ee.Initialize(project=PROJECT_ID)

print("Earth Engine connection: OK")


# --------------------------------------------------
# LOAD LISTING POINTS
# --------------------------------------------------

print("[2/6] Reading listing points...")

gdf = gpd.read_file(INPUT_GPKG)

if gdf.crs is None:
    raise ValueError("Input GeoPackage has no CRS.")

if "listing_id" not in gdf.columns:
    raise ValueError("listing_id column is missing.")

if not {"latitude", "longitude"}.issubset(gdf.columns):
    raise ValueError("latitude/longitude columns are missing.")

if gdf["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing_id values detected.")

if len(gdf) != 157:
    print(f"WARNING: Expected 157 listings, found {len(gdf)}.")

# Validate coordinates before sending them to GEE.
if not (
    gdf["latitude"].between(-90, 90).all()
    and gdf["longitude"].between(-180, 180).all()
):
    raise ValueError("Invalid geographic coordinates detected.")

print(f"Loaded {len(gdf)} listing points.")


# --------------------------------------------------
# CREATE BUFFER FEATURES
# --------------------------------------------------

print("[3/6] Creating 100-meter buffers...")

features = []

for _, row in gdf.iterrows():
    point = ee.Geometry.Point([
        float(row["longitude"]),
        float(row["latitude"])
    ])

    buffer = point.buffer(BUFFER_METERS)

    features.append(
        ee.Feature(
            buffer,
            {"listing_id": int(row["listing_id"])}
        )
    )

feature_collection = ee.FeatureCollection(features)

study_area = feature_collection.geometry().bounds()


# --------------------------------------------------
# SENTINEL-2 COLLECTION
# --------------------------------------------------

print("[4/6] Querying Sentinel-2 imagery...")

collection = (
    ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
    .filterBounds(study_area)
    .filterDate(START_DATE, END_DATE)
    .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 80))
)

image_count = collection.size().getInfo()

if image_count == 0:
    raise RuntimeError(
        "No Sentinel-2 images found for the selected period."
    )

mean_cloud = collection.aggregate_mean(
    "CLOUDY_PIXEL_PERCENTAGE"
).getInfo()

print(f"Images found: {image_count}")
print(f"Mean scene cloud percentage: {mean_cloud}")


# --------------------------------------------------
# CLOUD MASK AND SPECTRAL INDICES
# --------------------------------------------------

def mask_clouds(image):
    scl = image.select("SCL")

    # Remove cloud shadow, clouds, cirrus and snow.
    mask = (
        scl.neq(3)
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )

    return image.updateMask(mask)


print("[5/6] Building cloud-masked median composite...")

composite = (
    collection
    .map(mask_clouds)
    .median()
)

ndvi = (
    composite.normalizedDifference(["B8", "B4"])
    .rename("NDVI")
)

ndbi = (
    composite.normalizedDifference(["B11", "B8"])
    .rename("NDBI")
)

mndwi = (
    composite.normalizedDifference(["B3", "B11"])
    .rename("MNDWI")
)

spectral_image = (
    composite.select(["B2", "B3", "B4", "B8", "B11"])
    .addBands([ndvi, ndbi, mndwi])
)


# --------------------------------------------------
# EXTRACT BUFFER MEANS
# --------------------------------------------------

print("[6/6] Extracting features for listing buffers...")

reduced = spectral_image.reduceRegions(
    collection=feature_collection,
    reducer=ee.Reducer.mean(),
    scale=SCALE,
    tileScale=4
)

# 157 features and a small number of columns.
# Retrieve only the required attributes.
result = reduced.getInfo()

rows = []

for feature in result["features"]:
    properties = feature["properties"]
    rows.append(properties)

features_df = pd.DataFrame(rows)

expected_columns = [
    "listing_id",
    "NDVI",
    "NDBI",
    "MNDWI",
    "B2",
    "B3",
    "B4",
    "B8",
    "B11",
]

for column in expected_columns:
    if column not in features_df.columns:
        features_df[column] = None

features_df = features_df[expected_columns]

features_df["listing_id"] = pd.to_numeric(
    features_df["listing_id"], errors="raise"
).astype(int)

if features_df["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing IDs in Earth Engine output.")

# Preserve all original listing IDs, including rows with no valid pixels.
features_df = (
    pd.DataFrame({"listing_id": gdf["listing_id"].astype(int)})
    .merge(features_df, on="listing_id", how="left", validate="one_to_one")
)

features_df["valid_spectral_data"] = (
    features_df[["NDVI", "NDBI", "MNDWI"]]
    .notna()
    .all(axis=1)
)

features_df["buffer_m"] = BUFFER_METERS
features_df["scale_m"] = SCALE

features_df.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

metadata = {
    "project": "GIS-Parcel-Valuation",
    "earth_engine_project_id": PROJECT_ID,
    "dataset": "COPERNICUS/S2_SR_HARMONIZED",
    "period_start": START_DATE,
    "period_end_exclusive": END_DATE,
    "composite": "Cloud-masked median",
    "cloud_mask": "SCL classes 3, 8, 9, 10, 11 removed",
    "buffer_m": BUFFER_METERS,
    "scale_m": SCALE,
    "image_count": image_count,
    "mean_scene_cloud_percentage": mean_cloud,
    "listing_count": len(gdf),
    "valid_spectral_records": int(
        features_df["valid_spectral_data"].sum()
    ),
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "output": str(OUTPUT_CSV),
}

OUTPUT_METADATA.write_text(
    json.dumps(metadata, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print("\n========================================")
print("SENTINEL-2 FEATURE EXTRACTION COMPLETE")
print("========================================")
print("Output:", OUTPUT_CSV)
print("Metadata:", OUTPUT_METADATA)
print("Listings:", len(features_df))
print(
    "Valid spectral records:",
    int(features_df["valid_spectral_data"].sum())
)
print(features_df.head(10).to_string(index=False))
