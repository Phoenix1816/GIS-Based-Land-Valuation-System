
from pathlib import Path
from datetime import datetime, timezone
import json

import ee
import pandas as pd
import geopandas as gpd


ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = ROOT / "outputs" / "gis" / "value_points.gpkg"
OUTPUT_DIR = ROOT / "outputs" / "features"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "dem_terrain_features.csv"
OUTPUT_JSON = OUTPUT_DIR / "dem_metadata.json"

EE_PROJECT = "gis-parcel-valuation"

COLLECTION_ID = "COPERNICUS/DEM/GLO30_2024_1"

BUFFER_METERS = 100
SCALE_METERS = 30


# 1. INITIALIZE
print("[1/7] Initializing Google Earth Engine...")

ee.Initialize(project=EE_PROJECT)

print("Earth Engine connection: OK")


# 2. READ INPUT
print("[2/7] Reading listing points...")

gdf = gpd.read_file(INPUT_FILE)

required = ["listing_id", "latitude", "longitude"]

missing = [c for c in required if c not in gdf.columns]

if missing:
    raise ValueError(f"Missing columns: {missing}")

gdf = gdf.dropna(
    subset=["listing_id", "latitude", "longitude"]
).copy()

if gdf["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing_id detected.")

print(f"Loaded {len(gdf)} listing points.")


# 3. CREATE BUFFERS
print("[3/7] Creating 100-meter buffers...")

features = []

for _, row in gdf.iterrows():

    point = ee.Geometry.Point([
        float(row["longitude"]),
        float(row["latitude"])
    ])

    features.append(
        ee.Feature(
            point.buffer(BUFFER_METERS),
            {"listing_id": int(row["listing_id"])}
        )
    )

buffer_collection = ee.FeatureCollection(features)


# 4. LOAD DEM WITH NATIVE PROJECTION
print("[4/7] Loading Copernicus DEM GLO-30 2024_1...")

dem_collection = ee.ImageCollection(COLLECTION_ID)

image_count = dem_collection.size().getInfo()

if image_count == 0:
    raise RuntimeError("DEM collection is empty.")

# IMPORTANT:
# Preserve native projection before terrain calculations.
native_projection = dem_collection.first().select("DEM").projection()

dem = (
    dem_collection
    .select("DEM")
    .mosaic()
    .setDefaultProjection(native_projection)
    .rename("elevation")
)

print(f"DEM source images: {image_count}")
print("Native DEM projection assigned.")


# 5. CALCULATE SLOPE
print("[5/7] Calculating terrain slope...")

slope = (
    ee.Terrain.slope(dem)
    .rename("slope")
)

terrain = ee.Image.cat([
    dem,
    slope
])


# 6. REDUCE REGIONS
print("[6/7] Extracting terrain statistics...")

reducer = (
    ee.Reducer.mean()
    .combine(
        reducer2=ee.Reducer.minMax(),
        sharedInputs=True
    )
)

reduced = terrain.reduceRegions(
    collection=buffer_collection,
    reducer=reducer,
    scale=SCALE_METERS,
    tileScale=4
)

result = reduced.getInfo()

records = []

for feature in result["features"]:

    props = feature["properties"]

    elevation_mean = props.get("elevation_mean")
    slope_mean = props.get("slope_mean")

    records.append({
        "listing_id": props.get("listing_id"),

        "elevation_mean": elevation_mean,
        "elevation_min": props.get("elevation_min"),
        "elevation_max": props.get("elevation_max"),

        "slope_mean": slope_mean,
        "slope_min": props.get("slope_min"),
        "slope_max": props.get("slope_max"),

        "terrain_valid": (
            elevation_mean is not None
            and slope_mean is not None
        ),

        "buffer_m": BUFFER_METERS,
        "scale_m": SCALE_METERS
    })


# 7. VALIDATE AND SAVE
print("[7/7] Validating and saving...")

df = pd.DataFrame(records)

df = df.sort_values("listing_id").reset_index(drop=True)

if df["listing_id"].duplicated().any():
    raise RuntimeError("Duplicate listing_id in output.")

if len(df) != len(gdf):
    raise RuntimeError(
        f"Record mismatch: input={len(gdf)}, output={len(df)}"
    )

df.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

valid_count = int(df["terrain_valid"].sum())

metadata = {
    "dataset": COLLECTION_ID,
    "source": "Copernicus DEM GLO-30 2024_1",
    "dem_type": "Digital Surface Model (DSM)",
    "slope_method": "ee.Terrain.slope",
    "slope_unit": "degrees",
    "elevation_unit": "meters",
    "native_projection_preserved": True,
    "buffer_m": BUFFER_METERS,
    "scale_m": SCALE_METERS,
    "source_image_count": image_count,
    "input_listing_count": len(gdf),
    "output_listing_count": len(df),
    "valid_records": valid_count,
    "created_at_utc": datetime.now(
        timezone.utc
    ).isoformat()
}

with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(metadata, f, indent=4, ensure_ascii=False)


print("\n" + "=" * 45)
print("DEM TERRAIN EXTRACTION COMPLETE")
print("=" * 45)

print(f"Output: {OUTPUT_CSV}")
print(f"Metadata: {OUTPUT_JSON}")
print(f"Listings: {len(df)}")
print(f"Valid records: {valid_count}")

print("\nSample records:")
print(df.head(10).to_string(index=False))

print("\nTerrain summary:")
print(
    df[
        [
            "elevation_mean",
            "elevation_min",
            "elevation_max",
            "slope_mean",
            "slope_min",
            "slope_max"
        ]
    ].describe().round(3)
)

print("\nUnique slope means:",
      df["slope_mean"].nunique())

print("\nProcess completed.")
