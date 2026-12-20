
from pathlib import Path
import sqlite3
import geopandas as gpd
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[2]

DB = PROJECT_DIR / "source_readonly" / "listings.db"
GIS_DIR = PROJECT_DIR / "outputs" / "gis"

PARCELS = GIS_DIR / "parcel_boundaries.gpkg"

# 1. Parcel GeoPackage fields
parcels = gpd.read_file(
    PARCELS,
    layer="parcel_boundaries",
    engine="pyogrio"
)

print("\n========== PARCEL FIELDS ==========")
print(parcels.columns.tolist())

print("\n========== PARCEL SAMPLE ==========")
print(
    parcels.drop(columns="geometry")
    .head(5)
    .to_string(index=False)
)

# 2. SQLite: READ ONLY
connection = sqlite3.connect(
    f"file:{DB.as_posix()}?mode=ro",
    uri=True
)

try:
    print("\n========== CADASTRAL SCHEMA ==========")

    schema = pd.read_sql_query(
        "PRAGMA table_info(cadastral_records)",
        connection
    )

    print(schema[["name", "type"]].to_string(index=False))

    print("\n========== CADASTRAL SAMPLE ==========")

    sample = pd.read_sql_query(
        """
        SELECT
            listing_id,
            neighborhood,
            ada,
            parsel,
            resolution_status,
            location_kind,
            latitude,
            longitude
        FROM cadastral_records
        LIMIT 5
        """,
        connection
    )

    print(sample.to_string(index=False))

finally:
    connection.close()

print("\nSOURCE DATABASE MODIFIED: NO")
print("DATABASE ACCESS: READ ONLY")
