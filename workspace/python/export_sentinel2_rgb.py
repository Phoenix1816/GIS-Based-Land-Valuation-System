
from pathlib import Path
import json
import time

import ee
import geopandas as gpd


# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]

INPUT_GPKG = ROOT / "outputs" / "gis" / "value_points.gpkg"
OUTPUT_DIR = ROOT / "outputs" / "raster"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROJECT_ID = "gis-parcel-valuation"

START_DATE = "2025-12-19"
END_DATE = "2026-12-19"

OUTPUT_CRS = "EPSG:32636"
EXPORT_SCALE = 10

# --------------------------------------------------
# LOAD STUDY AREA
# --------------------------------------------------

print("Loading study area...")

points = gpd.read_file(INPUT_GPKG)

if points.empty:
    raise ValueError("Input GeoPackage contains no features.")

if points.crs is None:
    raise ValueError("Input layer has no CRS. Export stopped.")

points_projected = points.to_crs(OUTPUT_CRS)

# 3 km buffer around the convex hull
study_area = points_projected.geometry.union_all().convex_hull.buffer(3000)

aoi_gdf = gpd.GeoDataFrame(
    {"id": [1]},
    geometry=[study_area],
    crs=OUTPUT_CRS
)

aoi_wgs84 = aoi_gdf.to_crs("EPSG:4326")
bounds = aoi_wgs84.total_bounds

print("Study area bounds:", bounds)

# --------------------------------------------------
# EARTH ENGINE INITIALIZATION
# --------------------------------------------------

print("Initializing Google Earth Engine...")

ee.Initialize(project=PROJECT_ID)

aoi = ee.Geometry.Rectangle(
    [
        float(bounds[0]),
        float(bounds[1]),
        float(bounds[2]),
        float(bounds[3])
    ],
    proj="EPSG:4326",
    geodesic=False
)

# --------------------------------------------------
# SENTINEL-2 CLOUD MASK
# --------------------------------------------------

def mask_sentinel_clouds(image):
    scl = image.select("SCL")

    # Remove:
    # 3 = cloud shadow
    # 8 = medium probability cloud
    # 9 = high probability cloud
    # 10 = thin cirrus
    # 11 = snow / ice

    mask = (
        scl.neq(3)
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )

    return image.updateMask(mask)


print("Searching Sentinel-2 images...")

collection = (
    ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
    .filterBounds(aoi)
    .filterDate(START_DATE, END_DATE)
    .map(mask_sentinel_clouds)
)

image_count = collection.size().getInfo()

print("Available images:", image_count)

if image_count == 0:
    raise RuntimeError("No Sentinel-2 images found for this period.")

# --------------------------------------------------
# RGB COMPOSITE
# --------------------------------------------------

print("Creating RGB median composite...")

rgb = (
    collection
    .select(["B4", "B3", "B2"])
    .median()
    .clip(aoi)
    .toUint16()
)

# --------------------------------------------------
# EXPORT TO GOOGLE DRIVE
# --------------------------------------------------

print("Starting GeoTIFF export...")

task = ee.batch.Export.image.toDrive(
    image=rgb,
    description="Golbasi_Sentinel2_RGB",
    folder="GIS_PROJECT_EXPORTS",
    fileNamePrefix="golbasi_sentinel2_rgb",
    region=aoi,
    scale=EXPORT_SCALE,
    crs=OUTPUT_CRS,
    maxPixels=1e13,
    fileFormat="GeoTIFF"
)

task.start()

metadata = {
    "dataset": "COPERNICUS/S2_SR_HARMONIZED",
    "start_date": START_DATE,
    "end_date_exclusive": END_DATE,
    "image_count": image_count,
    "bands": ["B4", "B3", "B2"],
    "composite": "Median",
    "cloud_mask": "SCL classes 3, 8, 9, 10, 11 removed",
    "resolution_m": EXPORT_SCALE,
    "crs": OUTPUT_CRS,
    "study_area_buffer_m": 3000,
    "export_destination": "Google Drive / GIS_PROJECT_EXPORTS",
    "task_id": task.id
}

metadata_path = OUTPUT_DIR / "sentinel2_rgb_metadata.json"

with open(metadata_path, "w", encoding="utf-8") as f:
    json.dump(metadata, f, indent=4, ensure_ascii=False)

print("\n========== EXPORT STARTED ==========")
print("Task ID:", task.id)
print("Image count:", image_count)
print("Destination: Google Drive / GIS_PROJECT_EXPORTS")
print("Metadata:", metadata_path)
print("\nCheck the task status in Google Earth Engine.")
