
from pathlib import Path
import sqlite3
import re
import unicodedata

import pandas as pd
import geopandas as gpd

# --------------------------------------------------
# PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[2]
GIS_DIR = PROJECT_DIR / "outputs" / "gis"

SOURCE_DB = PROJECT_DIR / "source_readonly" / "listings.db"
INPUT_GPKG = GIS_DIR / "value_points_matched.gpkg"

OUTPUT_CSV = GIS_DIR / "cadastral_validation_report.csv"
OUTPUT_GPKG = GIS_DIR / "cadastral_validation.gpkg"
OUTPUT_SUMMARY = GIS_DIR / "cadastral_validation_summary.txt"

# --------------------------------------------------
# NORMALIZATION
# --------------------------------------------------

def normalize_text(value):
    if pd.isna(value):
        return ""

    value = str(value).strip().casefold()
    value = value.replace("ı", "i")

    value = unicodedata.normalize("NFKD", value)
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )

    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"\s+mahallesi$", "", value)
    value = re.sub(r"\s+mah\.?$", "", value)
    value = value.strip(" .-_")

    return value


def normalize_parcel_number(value):
    if pd.isna(value):
        return ""

    value = str(value).strip()

    # Convert values such as 123.0 to 123.
    if re.fullmatch(r"\d+\.0+", value):
        value = value.split(".")[0]

    return value.strip()


# --------------------------------------------------
# INPUT VALIDATION
# --------------------------------------------------

if not SOURCE_DB.exists():
    raise FileNotFoundError(SOURCE_DB)

if not INPUT_GPKG.exists():
    raise FileNotFoundError(INPUT_GPKG)

# --------------------------------------------------
# READ SPATIAL MATCH RESULTS
# --------------------------------------------------

points = gpd.read_file(
    INPUT_GPKG,
    layer="value_points_matched",
    engine="pyogrio"
)

required_fields = [
    "listing_id",
    "match_type",
    "match_count",
    "parcel_mahalle",
    "parcel_ada",
    "parcel_parsel"
]

missing = [
    field for field in required_fields
    if field not in points.columns
]

if missing:
    raise ValueError(
        f"Missing fields in spatial output: {missing}"
    )

print("Spatial records:", len(points))

# --------------------------------------------------
# READ CADASTRAL RECORDS: READ ONLY
# --------------------------------------------------

connection = sqlite3.connect(
    f"file:{SOURCE_DB.as_posix()}?mode=ro",
    uri=True
)

try:
    cadastre = pd.read_sql_query(
        """
        SELECT
            listing_id,
            neighborhood,
            ada,
            parsel,
            pafta,
            parcel_area_m2,
            resolution_status,
            location_kind,
            latitude,
            longitude
        FROM cadastral_records
        """,
        connection
    )
finally:
    connection.close()

print("Cadastral records:", len(cadastre))

# --------------------------------------------------
# NORMALIZE BOTH DATASETS
# --------------------------------------------------

points["spatial_neighborhood_key"] = (
    points["parcel_mahalle"].apply(normalize_text)
)

points["spatial_ada_key"] = (
    points["parcel_ada"].apply(normalize_parcel_number)
)

points["spatial_parsel_key"] = (
    points["parcel_parsel"].apply(normalize_parcel_number)
)

cadastre["cad_neighborhood_key"] = (
    cadastre["neighborhood"].apply(normalize_text)
)

cadastre["cad_ada_key"] = (
    cadastre["ada"].apply(normalize_parcel_number)
)

cadastre["cad_parsel_key"] = (
    cadastre["parsel"].apply(normalize_parcel_number)
)

# --------------------------------------------------
# BUILD CADASTRAL CANDIDATES PER LISTING
# --------------------------------------------------

cadastre_groups = {
    listing_id: group
    for listing_id, group in cadastre.groupby("listing_id")
}

results = []

for _, point in points.iterrows():

    listing_id = point["listing_id"]

    spatial_neighborhood = point["spatial_neighborhood_key"]
    spatial_ada = point["spatial_ada_key"]
    spatial_parsel = point["spatial_parsel_key"]

    candidates = cadastre_groups.get(
        listing_id,
        pd.DataFrame()
    )

    result = {
        "listing_id": listing_id,
        "listing_no": point.get("listing_no"),
        "spatial_match_type": point["match_type"],
        "spatial_match_count": point["match_count"],
        "spatial_neighborhood": point["parcel_mahalle"],
        "spatial_ada": point["parcel_ada"],
        "spatial_parsel": point["parcel_parsel"],
        "cadastral_record_count": len(candidates),
        "cadastral_neighborhood": None,
        "cadastral_ada": None,
        "cadastral_parsel": None,
        "cadastral_resolution_status": None,
        "validation_status": None
    }

    if candidates.empty:
        result["validation_status"] = "NO_CADASTRAL_RECORD"
        results.append(result)
        continue

    # Preserve the first candidate for readable report fields.
    first = candidates.iloc[0]

    result["cadastral_neighborhood"] = first["neighborhood"]
    result["cadastral_ada"] = first["ada"]
    result["cadastral_parsel"] = first["parsel"]
    result["cadastral_resolution_status"] = first[
        "resolution_status"
    ]

    if len(candidates) > 1:
        result["validation_status"] = "MULTIPLE_CADASTRAL_RECORDS"
        results.append(result)
        continue

    if point["match_type"] == "unmatched":
        result["validation_status"] = "SPATIAL_UNMATCHED"
        results.append(result)
        continue

    cad = candidates.iloc[0]

    cad_neighborhood = cad["cad_neighborhood_key"]
    cad_ada = cad["cad_ada_key"]
    cad_parsel = cad["cad_parsel_key"]

    if not cad_neighborhood or not cad_ada or not cad_parsel:
        result["validation_status"] = "INCOMPLETE_CADASTRAL_KEY"

    elif (
        spatial_neighborhood == cad_neighborhood
        and spatial_ada == cad_ada
        and spatial_parsel == cad_parsel
    ):
        result["validation_status"] = "EXACT_PARCEL_MATCH"

    elif (
        spatial_ada == cad_ada
        and spatial_parsel == cad_parsel
    ):
        result["validation_status"] = "ADA_PARSEL_MATCH_NEIGHBORHOOD_DIFF"

    else:
        result["validation_status"] = "PARCEL_KEY_MISMATCH"

    results.append(result)

# --------------------------------------------------
# CREATE REPORT
# --------------------------------------------------

report = pd.DataFrame(results)

status_counts = (
    report["validation_status"]
    .value_counts()
    .to_dict()
)

# --------------------------------------------------
# WRITE CSV
# --------------------------------------------------

report.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

# --------------------------------------------------
# WRITE GEOPACKAGE
# --------------------------------------------------

if OUTPUT_GPKG.exists():
    OUTPUT_GPKG.unlink()

output_gdf = points.merge(
    report[
        ["listing_id", "validation_status",
         "cadastral_record_count"]
    ],
    on="listing_id",
    how="left"
)

output_gdf.to_file(
    OUTPUT_GPKG,
    layer="cadastral_validation",
    driver="GPKG",
    engine="pyogrio"
)

# --------------------------------------------------
# SUMMARY
# --------------------------------------------------

summary_lines = [
    "CADASTRAL VALIDATION SUMMARY",
    "============================",
    "",
    f"Spatial point records: {len(points)}",
    f"Cadastral source records: {len(cadastre)}",
    f"Validated report records: {len(report)}",
    "",
    "VALIDATION RESULTS:"
]

for status, count in status_counts.items():
    summary_lines.append(f"{status}: {count}")

summary_lines += [
    "",
    f"CSV: {OUTPUT_CSV}",
    f"GeoPackage: {OUTPUT_GPKG}",
    "",
    "SOURCE DATABASE MODIFIED: NO",
    "SOURCE DATABASE ACCESS: READ ONLY",
    "SOURCE ZIP MODIFIED: NO",
    "INPUT GEOPACKAGES MODIFIED: NO"
]

summary_text = "\n".join(summary_lines)

OUTPUT_SUMMARY.write_text(
    summary_text,
    encoding="utf-8"
)

# --------------------------------------------------
# VERIFY
# --------------------------------------------------

check = gpd.read_file(
    OUTPUT_GPKG,
    layer="cadastral_validation",
    engine="pyogrio"
)

print("\n" + summary_text)
print("\nVerified GeoPackage records:", len(check))
print("CADASTRAL VALIDATION COMPLETED.")
