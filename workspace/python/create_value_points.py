
from pathlib import Path
import geopandas as gpd
import pandas as pd

# --------------------------------------------------
# PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[2]
GIS_DIR = PROJECT_DIR / "outputs" / "gis"

POINTS_FILE = GIS_DIR / "value_points.gpkg"
PARCELS_FILE = GIS_DIR / "parcel_boundaries.gpkg"

OUTPUT_GPKG = GIS_DIR / "value_points_matched.gpkg"
OUTPUT_CSV = GIS_DIR / "spatial_match_report.csv"
SUMMARY_FILE = GIS_DIR / "spatial_match_summary.txt"

# --------------------------------------------------
# CHECK INPUT FILES
# --------------------------------------------------

for file in [POINTS_FILE, PARCELS_FILE]:
    if not file.exists():
        raise FileNotFoundError(f"Input file not found: {file}")

# --------------------------------------------------
# READ EXISTING DERIVED DATA
# --------------------------------------------------

points = gpd.read_file(
    POINTS_FILE,
    layer="value_points",
    engine="pyogrio"
)

parcels = gpd.read_file(
    PARCELS_FILE,
    layer="parcel_boundaries",
    engine="pyogrio"
)

print("POINTS:", len(points))
print("PARCELS:", len(parcels))
print("POINT CRS:", points.crs)
print("PARCEL CRS:", parcels.crs)

# --------------------------------------------------
# CRS VALIDATION
# --------------------------------------------------

if points.crs is None or parcels.crs is None:
    raise ValueError("One or both layers have no CRS.")

if points.crs != parcels.crs:
    parcels = parcels.to_crs(points.crs)

# Reset indices to create stable feature identifiers.
points = points.reset_index(drop=True)
parcels = parcels.reset_index(drop=True)

parcels["parcel_feature_id"] = range(1, len(parcels) + 1)

# Prefix parcel attributes to avoid field-name collisions.
parcel_attributes = [
    column for column in parcels.columns
    if column != "geometry"
    and column != "parcel_feature_id"
]

parcels = parcels.rename(
    columns={column: f"parcel_{column}" for column in parcel_attributes}
)

# --------------------------------------------------
# SPATIAL JOIN
# --------------------------------------------------

# Intersects includes points inside polygons and points
# that touch polygon boundaries.
joined = gpd.sjoin(
    points,
    parcels,
    how="left",
    predicate="intersects"
)

# --------------------------------------------------
# CLASSIFY MATCHES
# --------------------------------------------------

parcel_geometry = parcels.geometry

def classify_match(row):
    parcel_index = row["index_right"]

    if pd.isna(parcel_index):
        return "unmatched"

    polygon = parcel_geometry.loc[int(parcel_index)]

    if row.geometry.within(polygon):
        return "within"

    if row.geometry.intersects(polygon):
        return "intersects"

    return "unmatched"


joined["match_type"] = joined.apply(
    classify_match,
    axis=1
)

# --------------------------------------------------
# COUNT MATCHES PER LISTING
# --------------------------------------------------

match_counts = (
    joined.groupby("listing_id")["parcel_feature_id"]
    .count()
    .to_dict()
)

joined["match_count"] = (
    joined["listing_id"].map(match_counts).fillna(0).astype(int)
)

joined.loc[
    joined["match_count"] > 1,
    "match_type"
] = "multiple_matches"

# --------------------------------------------------
# SUMMARY
# --------------------------------------------------

total_points = len(points)

matched_ids = joined.loc[
    joined["match_count"] > 0,
    "listing_id"
].nunique()

unmatched_ids = joined.loc[
    joined["match_count"] == 0,
    "listing_id"
].nunique()

multiple_ids = joined.loc[
    joined["match_count"] > 1,
    "listing_id"
].nunique()

within_rows = (
    joined["match_type"] == "within"
).sum()

intersects_rows = (
    joined["match_type"] == "intersects"
).sum()

unmatched_rows = (
    joined["match_type"] == "unmatched"
).sum()

# --------------------------------------------------
# WRITE DERIVED OUTPUTS ONLY
# --------------------------------------------------

if OUTPUT_GPKG.exists():
    OUTPUT_GPKG.unlink()

joined.to_file(
    OUTPUT_GPKG,
    layer="value_points_matched",
    driver="GPKG",
    engine="pyogrio"
)

joined.drop(columns="geometry").to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

summary = f"""
SPATIAL MATCH ANALYSIS
======================

Input point records: {total_points}
Input parcel records: {len(parcels)}

Unique matched listings: {matched_ids}
Unique unmatched listings: {unmatched_ids}
Listings with multiple parcel matches: {multiple_ids}

Within match rows: {within_rows}
Boundary/intersects match rows: {intersects_rows}
Unmatched rows: {unmatched_rows}

CRS: {points.crs}

OUTPUT FILES:
{OUTPUT_GPKG}
{OUTPUT_CSV}

SOURCE DATABASE MODIFIED: NO
SOURCE ZIP MODIFIED: NO
INPUT GEOPACKAGES MODIFIED: NO
"""

SUMMARY_FILE.write_text(summary, encoding="utf-8")

# --------------------------------------------------
# VERIFY
# --------------------------------------------------

check = gpd.read_file(
    OUTPUT_GPKG,
    layer="value_points_matched",
    engine="pyogrio"
)

print(summary)
print("Verified output records:", len(check))
print("SPATIAL MATCH ANALYSIS COMPLETED.")
