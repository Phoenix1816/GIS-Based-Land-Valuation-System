
import json
import time
from pathlib import Path

import ee
import geopandas as gpd
import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_GPKG = (
    PROJECT_ROOT / "outputs" / "gis" / "value_points.gpkg"
)

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "features"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "dynamic_world_features.csv"
OUTPUT_METADATA = OUTPUT_DIR / "dynamic_world_metadata.json"

GEE_PROJECT = "gis-parcel-valuation"

START_DATE = "2025-01-01"
END_DATE = "2026-01-01"  # End date is exclusive

BUFFER_METERS = 500
SCALE_METERS = 10
BATCH_SIZE = 25


# --------------------------------------------------
# EARTH ENGINE INITIALIZATION
# --------------------------------------------------

print("[1/7] Initializing Google Earth Engine...")

try:
    ee.Initialize(project=GEE_PROJECT)
except Exception:
    ee.Authenticate()
    ee.Initialize(project=GEE_PROJECT)

print("GEE connection successful.")


# --------------------------------------------------
# READ LISTING POINTS
# --------------------------------------------------

print("[2/7] Reading listing points...")

gdf = gpd.read_file(INPUT_GPKG, layer="value_points")

if "listing_id" not in gdf.columns:
    raise ValueError("listing_id column not found.")

if gdf.crs is None:
    raise ValueError("Input GeoPackage has no CRS.")

gdf = gdf.to_crs("EPSG:4326")

if gdf["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing_id values detected.")

print(f"Loaded {len(gdf)} listing points.")


# --------------------------------------------------
# CREATE BUFFER FEATURES
# --------------------------------------------------

print("[3/7] Creating 500m buffers...")

features = []

for _, row in gdf.iterrows():

    point = row.geometry

    if point is None or point.is_empty:
        continue

    ee_point = ee.Geometry.Point(
        [float(point.x), float(point.y)]
    )

    buffer_geometry = ee_point.buffer(BUFFER_METERS)

    features.append(
        ee.Feature(
            buffer_geometry,
            {
                "listing_id": str(row["listing_id"])
            }
        )
    )

print(f"Created {len(features)} buffer geometries.")


# --------------------------------------------------
# LOAD DYNAMIC WORLD
# --------------------------------------------------

print("[4/7] Loading Dynamic World collection...")

study_area = ee.FeatureCollection(features).geometry()

dw = (
    ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
    .filterDate(START_DATE, END_DATE)
    .filterBounds(study_area)
)

image_count = dw.size().getInfo()

print(f"Dynamic World images: {image_count}")

if image_count == 0:
    raise RuntimeError("No Dynamic World images found.")

# Mean built probability across observations
built_probability = (
    dw.select("built")
    .mean()
    .rename("built_probability_mean")
)

# For every observation, determine whether
# the dominant land-cover class is built (label 6).
built_observation_frequency = (
    dw.map(
        lambda image: (
            image.select("label")
            .eq(6)
            .rename("built_observation")
            .toFloat()
        )
    )
    .mean()
    .rename("builtup_pixel_share")
)

# Number of valid observations per pixel
observation_count = (
    dw.select("built")
    .count()
    .rename("dw_observation_count")
)

composite = (
    built_probability
    .addBands(built_observation_frequency)
    .addBands(observation_count)
)

print("Dynamic World composite prepared.")


# --------------------------------------------------
# REDUCE IN BATCHES
# --------------------------------------------------

print("[5/7] Extracting zonal statistics...")

all_results = []

for start in range(0, len(features), BATCH_SIZE):

    end = min(start + BATCH_SIZE, len(features))

    batch_features = ee.FeatureCollection(
        features[start:end]
    )

    print(f"Processing listings {start + 1}-{end}...")

    reduced = composite.reduceRegions(
        collection=batch_features,
        reducer=ee.Reducer.mean(),
        scale=SCALE_METERS,
        tileScale=4
    )

    batch_results = reduced.getInfo()["features"]

    for feature in batch_results:

        properties = feature.get("properties", {})

        all_results.append({
            "listing_id": str(properties.get("listing_id")),
            "built_probability_mean":
                properties.get("built_probability_mean"),
            "builtup_pixel_share":
                properties.get("builtup_pixel_share"),
            "dw_observation_count":
                properties.get("dw_observation_count")
        })

    print(f"Completed {end}/{len(features)}.")

    time.sleep(1)


# --------------------------------------------------
# VALIDATION
# --------------------------------------------------

print("[6/7] Validating results...")

result_df = pd.DataFrame(all_results)

result_df = result_df.drop_duplicates(
    subset=["listing_id"]
)

result_df["listing_id"] = result_df["listing_id"].astype(str)

if len(result_df) != len(gdf):
    raise RuntimeError(
        f"Expected {len(gdf)} records, got {len(result_df)}."
    )

if result_df["listing_id"].duplicated().any():
    raise RuntimeError("Duplicate listing IDs in output.")

feature_columns = [
    "built_probability_mean",
    "builtup_pixel_share",
    "dw_observation_count"
]

print("\nMissing values:")
print(result_df[feature_columns].isna().sum())

print("\nFeature summary:")
print(result_df[feature_columns].describe().round(4))

# Check expected ranges
for column in [
    "built_probability_mean",
    "builtup_pixel_share"
]:
    valid = result_df[column].dropna()

    if not valid.between(0, 1).all():
        raise RuntimeError(
            f"Unexpected values in {column}."
        )


# --------------------------------------------------
# SAVE OUTPUTS
# --------------------------------------------------

print("[7/7] Saving outputs...")

result_df.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

metadata = {
    "dataset": "GOOGLE/DYNAMICWORLD/V1",
    "gee_project": GEE_PROJECT,
    "start_date": START_DATE,
    "end_date_exclusive": END_DATE,
    "buffer_meters": BUFFER_METERS,
    "scale_meters": SCALE_METERS,
    "image_count": image_count,
    "listing_count": len(result_df),
    "valid_records": int(
        result_df[feature_columns].notna().all(axis=1).sum()
    ),
    "features": {
        "built_probability_mean":
            "Mean Dynamic World built-class probability.",
        "builtup_pixel_share":
            "Mean frequency of observations classified as built (label 6), spatially averaged over the buffer.",
        "dw_observation_count":
            "Mean number of valid observations per pixel in the buffer."
    },
    "output": str(OUTPUT_CSV)
}

with open(
    OUTPUT_METADATA,
    "w",
    encoding="utf-8"
) as file:
    json.dump(
        metadata,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\n" + "=" * 55)
print("DYNAMIC WORLD EXTRACTION COMPLETE")
print("=" * 55)

print(f"Output: {OUTPUT_CSV}")
print(f"Metadata: {OUTPUT_METADATA}")
print(f"Listings: {len(result_df)}")
print(
    "Complete records:",
    metadata["valid_records"]
)
