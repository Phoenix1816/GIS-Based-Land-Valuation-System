from pathlib import Path
from datetime import datetime, timezone
import json

import ee
import pandas as pd
import geopandas as gpd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    PROJECT_ROOT
    / "outputs"
    / "gis"
    / "value_points.gpkg"
)

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "features"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "viirs_features.csv"
OUTPUT_JSON = OUTPUT_DIR / "viirs_metadata.json"

EE_PROJECT = "gis-parcel-valuation"

START_DATE = "2025-12-01"
END_DATE = "2026-10-01"

BUFFER_METERS = 500
SCALE_METERS = 463.83

COLLECTION_ID = "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG"


# --------------------------------------------------
# 1. INITIALIZE EARTH ENGINE
# --------------------------------------------------

print("[1/7] Initializing Google Earth Engine...")

ee.Initialize(project=EE_PROJECT)

print("Earth Engine connection: OK")


# --------------------------------------------------
# 2. READ LISTING POINTS
# --------------------------------------------------

print("[2/7] Reading listing points...")

gdf = gpd.read_file(INPUT_FILE)

required_columns = [
    "listing_id",
    "latitude",
    "longitude"
]

missing_columns = [
    col for col in required_columns
    if col not in gdf.columns
]

if missing_columns:
    raise ValueError(
        f"Missing required columns: {missing_columns}"
    )

if gdf["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing_id detected.")

gdf = gdf.dropna(
    subset=["listing_id", "latitude", "longitude"]
).copy()

print(f"Loaded {len(gdf)} listing points.")


# --------------------------------------------------
# 3. CREATE 500M BUFFERS
# --------------------------------------------------

print("[3/7] Creating 500-meter buffers...")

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
            {
                "listing_id": int(row["listing_id"])
            }
        )
    )

buffer_collection = ee.FeatureCollection(features)


# --------------------------------------------------
# 4. LOAD VIIRS DATA
# --------------------------------------------------

print("[4/7] Querying VIIRS monthly imagery...")

collection = (
    ee.ImageCollection(COLLECTION_ID)
    .filterDate(START_DATE, END_DATE)
)

image_count = collection.size().getInfo()

print(f"Monthly images found: {image_count}")

if image_count == 0:
    raise RuntimeError(
        "No VIIRS images found for the selected date range."
    )


# --------------------------------------------------
# 5. QUALITY MASK AND COMPOSITE
# --------------------------------------------------

print("[5/7] Building quality-masked VIIRS composite...")


def mask_low_coverage(image):

    coverage = image.select("cf_cvg")

    # Exclude pixels with zero cloud-free observations.
    return image.updateMask(coverage.gt(0))


masked_collection = collection.map(mask_low_coverage)

radiance = (
    masked_collection
    .select("avg_rad")
    .median()
    .rename("VIIRS")
)

coverage = (
    masked_collection
    .select("cf_cvg")
    .mean()
    .rename("coverage")
)

composite = ee.Image.cat([
    radiance,
    coverage
])


# --------------------------------------------------
# 6. EXTRACT FEATURES
# --------------------------------------------------

print("[6/7] Extracting VIIRS features...")

reducer = (
    ee.Reducer.mean()
    .combine(
        reducer2=ee.Reducer.minMax(),
        sharedInputs=True
    )
)

reduced = composite.reduceRegions(
    collection=buffer_collection,
    reducer=reducer,
    scale=SCALE_METERS,
    tileScale=4
)

result = reduced.getInfo()

records = []

for feature in result["features"]:

    props = feature["properties"]

    records.append({
        "listing_id": props.get("listing_id"),

        "VIIRS_mean": props.get("VIIRS_mean"),
        "VIIRS_min": props.get("VIIRS_min"),
        "VIIRS_max": props.get("VIIRS_max"),

        "VIIRS_coverage_mean": props.get("coverage_mean"),

        "VIIRS_valid": (
            props.get("VIIRS_mean") is not None
        ),

        "buffer_m": BUFFER_METERS,
        "scale_m": SCALE_METERS
    })


# --------------------------------------------------
# 7. SAVE OUTPUTS
# --------------------------------------------------

print("[7/7] Saving feature outputs...")

df = pd.DataFrame(records)

df = df.sort_values("listing_id").reset_index(drop=True)

if df["listing_id"].duplicated().any():
    raise RuntimeError(
        "Duplicate listing_id detected in VIIRS output."
    )

if len(df) != len(gdf):
    raise RuntimeError(
        f"Record count mismatch: input={len(gdf)}, "
        f"output={len(df)}"
    )

df.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

valid_count = int(df["VIIRS_valid"].sum())

metadata = {
    "dataset": COLLECTION_ID,
    "provider": "NOAA / Earth Observation Group",
    "start_date": START_DATE,
    "end_date_exclusive": END_DATE,
    "image_count": image_count,
    "composite": "Median monthly avg_rad",
    "quality_mask": "cf_cvg > 0",
    "radiance_band": "avg_rad",
    "coverage_band": "cf_cvg",
    "buffer_m": BUFFER_METERS,
    "scale_m": SCALE_METERS,
    "input_listing_count": len(gdf),
    "output_listing_count": len(df),
    "valid_records": valid_count,
    "created_at_utc": datetime.now(
        timezone.utc
    ).isoformat()
}

with open(
    OUTPUT_JSON,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        metadata,
        f,
        indent=4,
        ensure_ascii=False
    )


# --------------------------------------------------
# SUMMARY
# --------------------------------------------------

print("\n" + "=" * 45)
print("VIIRS FEATURE EXTRACTION COMPLETE")
print("=" * 45)

print(f"Output: {OUTPUT_CSV}")
print(f"Metadata: {OUTPUT_JSON}")

print(f"Listings: {len(df)}")
print(f"Valid records: {valid_count}")

print("\nSample records:")

print(
    df.head(10).to_string(index=False)
)

print("\nVIIRS summary:")

print(
    df[
        [
            "VIIRS_mean",
            "VIIRS_min",
            "VIIRS_max",
            "VIIRS_coverage_mean"
        ]
    ].describe().round(4)
)

print("\nProcess completed.")