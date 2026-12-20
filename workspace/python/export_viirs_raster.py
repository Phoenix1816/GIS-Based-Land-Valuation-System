
import ee
import geopandas as gpd
from pathlib import Path
import json

# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_GPKG = PROJECT_ROOT / "outputs/gis/value_points.gpkg"
OUTPUT_DIR = PROJECT_ROOT / "outputs/raster"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------
# GOOGLE EARTH ENGINE
# --------------------------------------------------

print("\n[1/6] Initializing Google Earth Engine...")

ee.Initialize(project="gis-parcel-valuation")

print("Earth Engine initialized successfully.")

# --------------------------------------------------
# STUDY AREA
# --------------------------------------------------

print("\n[2/6] Loading study area...")

gdf = gpd.read_file(INPUT_GPKG)

print("Loaded records:", len(gdf))
print("Input CRS:", gdf.crs)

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

print("Study area prepared.")

# --------------------------------------------------
# VIIRS DATASET
# --------------------------------------------------

print("\n[3/6] Loading VIIRS Night Lights...")

START_DATE = "2025-12-01"
END_DATE = "2026-10-01"

collection = (
    ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG")
    .filterDate(START_DATE, END_DATE)
    .filterBounds(aoi)
)

image_count = collection.size().getInfo()

print("Available monthly images:", image_count)

if image_count == 0:
    raise RuntimeError("No VIIRS images found for the selected period.")

# --------------------------------------------------
# CLOUD / COVERAGE MASK AND COMPOSITE
# --------------------------------------------------

print("\n[4/6] Creating VIIRS composite...")

def mask_low_coverage(image):
    coverage = image.select("cf_cvg")
    return image.updateMask(coverage.gt(0)).select("avg_rad")

viirs = (
    collection
    .map(mask_low_coverage)
    .median()
    .rename("nightlight_radiance")
    .clip(aoi)
    .toFloat()
)

print("VIIRS median composite prepared.")

# --------------------------------------------------
# GOOGLE DRIVE EXPORT
# --------------------------------------------------

print("\n[5/6] Starting Google Drive export...")

task = ee.batch.Export.image.toDrive(
    image=viirs,
    description="Golbasi_VIIRS_Nightlights",
    folder="GIS_PROJECT_EXPORTS",
    fileNamePrefix="golbasi_viirs_nightlights",
    region=aoi,
    scale=500,
    crs="EPSG:32636",
    maxPixels=1e13,
    fileFormat="GeoTIFF"
)

task.start()

# --------------------------------------------------
# METADATA
# --------------------------------------------------

metadata = {
    "dataset": "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG",
    "area": "Gölbaşı, Ankara, Türkiye",
    "start_date": START_DATE,
    "end_date_exclusive": END_DATE,
    "image_count": image_count,
    "band": "avg_rad",
    "composite": "Median",
    "coverage_mask": "cf_cvg > 0",
    "scale_m": 500,
    "crs": "EPSG:32636",
    "task_id": task.id
}

metadata_path = OUTPUT_DIR / "viirs_raster_metadata.json"

with open(metadata_path, "w", encoding="utf-8") as f:
    json.dump(metadata, f, indent=4, ensure_ascii=False)

print("\n" + "=" * 55)
print("VIIRS EXPORT SUCCESSFULLY SUBMITTED")
print("=" * 55)

print("Task ID:", task.id)
print("Images:", image_count)
print("Google Drive folder: GIS_PROJECT_EXPORTS")
print("Output: golbasi_viirs_nightlights.tif")
print("Metadata:", metadata_path)
print("\nCheck Google Earth Engine Tasks for completion.")
