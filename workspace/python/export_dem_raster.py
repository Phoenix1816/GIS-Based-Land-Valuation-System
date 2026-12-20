
import ee
import geopandas as gpd
from pathlib import Path
import json
import sys

# ============================================================
# PROJECT CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_GPKG = PROJECT_ROOT / "outputs" / "gis" / "value_points.gpkg"
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "raster"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

EE_PROJECT = "gis-parcel-valuation"
DRIVE_FOLDER = "GIS_PROJECT_EXPORTS"

# ============================================================
# 1. INITIALIZE EARTH ENGINE
# ============================================================

print("\n[1/6] Initializing Google Earth Engine...")

try:
    ee.Initialize(project=EE_PROJECT)
    print("Earth Engine initialized successfully.")

except Exception as e:
    print("\nEarth Engine initialization failed.")
    print("Run: earthengine authenticate")
    print("Error:", e)
    sys.exit(1)

# ============================================================
# 2. LOAD STUDY AREA
# ============================================================

print("\n[2/6] Loading study area...")

if not INPUT_GPKG.exists():
    print("ERROR: Input GeoPackage not found:", INPUT_GPKG)
    sys.exit(1)

try:
    gdf = gpd.read_file(INPUT_GPKG)

    if gdf.empty:
        raise ValueError("GeoPackage contains no features.")

    if gdf.crs is None:
        raise ValueError("Input GeoPackage has no CRS.")

    print("Loaded records:", len(gdf))
    print("Input CRS:", gdf.crs)

    study_area = (
        gdf.geometry
        .dropna()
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
        [minx, miny, maxx, maxy],
        proj="EPSG:4326",
        geodesic=False
    )

    print("Study area bounds:", [minx, miny, maxx, maxy])

except Exception as e:
    print("Study area loading failed:", e)
    sys.exit(1)

# ============================================================
# 3. LOAD COPERNICUS DEM
# ============================================================

print("\n[3/6] Loading Copernicus GLO-30 DEM...")

try:
    dem_collection = ee.ImageCollection(
        "COPERNICUS/DEM/GLO30"
    ).select("DEM")

    native_projection = (
        dem_collection
        .first()
        .select("DEM")
        .projection()
    )

    dem = (
        dem_collection
        .mosaic()
        .setDefaultProjection(native_projection)
        .clip(aoi)
    )

    print("DEM collection loaded.")

except Exception as e:
    print("DEM loading failed:", e)
    sys.exit(1)

# ============================================================
# 4. CREATE ELEVATION AND SLOPE RASTERS
# ============================================================

print("\n[4/6] Creating elevation and slope rasters...")

dem_export = (
    dem
    .rename("elevation_m")
    .toFloat()
)

slope_export = (
    ee.Terrain.slope(dem)
    .rename("slope_degrees")
    .toFloat()
)

print("Elevation raster prepared.")
print("Slope raster prepared.")

# ============================================================
# 5. EXPORT TO GOOGLE DRIVE
# ============================================================

print("\n[5/6] Starting Google Drive exports...")

try:
    task_dem = ee.batch.Export.image.toDrive(
        image=dem_export,
        description="Golbasi_DEM",
        folder=DRIVE_FOLDER,
        fileNamePrefix="golbasi_dem",
        region=aoi,
        scale=30,
        crs="EPSG:32636",
        maxPixels=1e13,
        fileFormat="GeoTIFF"
    )

    task_dem.start()

    print("DEM export started.")
    print("DEM Task ID:", task_dem.id)

    task_slope = ee.batch.Export.image.toDrive(
        image=slope_export,
        description="Golbasi_Slope",
        folder=DRIVE_FOLDER,
        fileNamePrefix="golbasi_slope",
        region=aoi,
        scale=30,
        crs="EPSG:32636",
        maxPixels=1e13,
        fileFormat="GeoTIFF"
    )

    task_slope.start()

    print("Slope export started.")
    print("Slope Task ID:", task_slope.id)

except Exception as e:
    print("Export initialization failed:", e)
    sys.exit(1)

# ============================================================
# 6. SAVE METADATA
# ============================================================

metadata = {
    "dataset": "COPERNICUS/DEM/GLO30",
    "area": "Golbasi, Ankara, Türkiye",
    "crs": "EPSG:32636",
    "scale_m": 30,
    "buffer_m": 3000,
    "input_records": len(gdf),
    "dem_task_id": task_dem.id,
    "slope_task_id": task_slope.id,
    "dem_status": task_dem.status(),
    "slope_status": task_slope.status()
}

metadata_path = OUTPUT_DIR / "dem_raster_metadata.json"

with open(metadata_path, "w", encoding="utf-8") as f:
    json.dump(metadata, f, indent=4, ensure_ascii=False)

# ============================================================
# FINAL
# ============================================================

print("\n" + "=" * 55)
print("EXPORT TASKS SUCCESSFULLY SUBMITTED")
print("=" * 55)

print("\nDEM:")
print("Task ID:", task_dem.id)
print("Status:", task_dem.status().get("state"))

print("\nSLOPE:")
print("Task ID:", task_slope.id)
print("Status:", task_slope.status().get("state"))

print("\nGoogle Drive folder:", DRIVE_FOLDER)
print("Metadata:", metadata_path)

print("\nIMPORTANT:")
print("Exports are asynchronous.")
print("Check Google Earth Engine Tasks for completion.")
