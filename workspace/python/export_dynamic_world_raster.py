
import ee
import geopandas as gpd
from pathlib import Path
import json
from datetime import datetime, timezone

# --------------------------------------------------
# PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_GPKG = PROJECT_ROOT / "outputs/gis/value_points.gpkg"
OUTPUT_DIR = PROJECT_ROOT / "outputs/raster"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------
# SETTINGS
# --------------------------------------------------

EE_PROJECT = "gis-parcel-valuation"

START_DATE = "2025-01-01"
END_DATE = "2026-01-01"

DRIVE_FOLDER = "GIS_PROJECT_EXPORTS"

# --------------------------------------------------
# 1. INITIALIZE EARTH ENGINE
# --------------------------------------------------

print("\n[1/5] Initializing Google Earth Engine...")

ee.Initialize(project=EE_PROJECT)

print("Earth Engine initialized successfully.")

# --------------------------------------------------
# 2. LOAD STUDY AREA
# --------------------------------------------------

print("\n[2/5] Loading study area...")

gdf = gpd.read_file(INPUT_GPKG)

if gdf.crs is None:
    raise ValueError("Input GeoPackage has no CRS.")

study_area = (
    gdf.geometry
    .union_all()
    .convex_hull
    .buffer(3000)
)

study_area_wgs84 = gpd.GeoSeries(
    [study_area],
    crs=gdf.crs
).to_crs("EPSG:4326").iloc[0]

minx, miny, maxx, maxy = study_area_wgs84.bounds

aoi = ee.Geometry.Rectangle(
    [minx, miny, maxx, maxy]
)

print(f"Loaded records: {len(gdf)}")
print("Study area prepared.")

# --------------------------------------------------
# 3. LOAD DYNAMIC WORLD
# --------------------------------------------------

print("\n[3/5] Loading Dynamic World collection...")

collection = (
    ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
    .filterBounds(aoi)
    .filterDate(START_DATE, END_DATE)
    .select("label")
)

image_count = collection.size().getInfo()

if image_count == 0:
    raise RuntimeError("No Dynamic World images found.")

print(f"Available images: {image_count}")

# Temporal majority class
land_cover = (
    collection
    .reduce(ee.Reducer.mode())
    .rename("land_cover_class")
    .clip(aoi)
    .toUint8()
)

print("Land cover classification prepared.")

# --------------------------------------------------
# 4. EXPORT TO GOOGLE DRIVE
# --------------------------------------------------

print("\n[4/5] Starting Google Drive export...")

task = ee.batch.Export.image.toDrive(
    image=land_cover,
    description="Golbasi_Dynamic_World_Land_Cover",
    folder=DRIVE_FOLDER,
    fileNamePrefix="golbasi_dynamic_world_land_cover",
    region=aoi,
    scale=10,
    crs="EPSG:32636",
    maxPixels=1e13,
    fileFormat="GeoTIFF"
)

task.start()

print("Export task submitted.")

# --------------------------------------------------
# 5. SAVE METADATA
# --------------------------------------------------

metadata = {
    "dataset": "GOOGLE/DYNAMICWORLD/V1",
    "area": "Golbasi, Ankara, Türkiye",
    "period_start": START_DATE,
    "period_end_exclusive": END_DATE,
    "image_count": image_count,
    "method": "Temporal mode of Dynamic World label",
    "resolution_m": 10,
    "crs": "EPSG:32636",
    "classes": {
        "0": "Water",
        "1": "Trees",
        "2": "Grass",
        "3": "Flooded Vegetation",
        "4": "Crops",
        "5": "Shrub and Scrub",
        "6": "Built Area",
        "7": "Bare Ground",
        "8": "Snow and Ice"
    },
    "task_id": task.id,
    "created_at_utc": datetime.now(timezone.utc).isoformat()
}

metadata_path = OUTPUT_DIR / "dynamic_world_raster_metadata.json"

with open(metadata_path, "w", encoding="utf-8") as file:
    json.dump(metadata, file, indent=4, ensure_ascii=False)

print("\n" + "=" * 55)
print("DYNAMIC WORLD EXPORT SUBMITTED")
print("=" * 55)
print("Task ID:", task.id)
print("Images:", image_count)
print("Google Drive folder:", DRIVE_FOLDER)
print("Output: golbasi_dynamic_world_land_cover.tif")
print("Metadata:", metadata_path)
print("\nCheck Google Earth Engine Tasks for completion.")
