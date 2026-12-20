
from pathlib import Path
import pandas as pd
import geopandas as gpd

BASE = Path(__file__).resolve().parents[2]
GIS = BASE / "outputs" / "gis"

FILES = {
    "regression_dataset": GIS / "regression_dataset.csv",
    "spatial_matches": GIS / "value_points_matched.gpkg",
    "cadastral_validation": GIS / "cadastral_validation_report.csv",
}

print("\n========== MODEL INPUT AUDIT ==========\n")

for name, path in FILES.items():
    print(f"\n--- {name} ---")
    print("Path:", path)
    print("Exists:", path.exists())

    if not path.exists():
        print("FILE NOT FOUND")
        continue

    try:
        if path.suffix.lower() == ".gpkg":
            gdf = gpd.read_file(path)
            print("Rows:", len(gdf))
            print("CRS:", gdf.crs)
            print("Geometry:", gdf.geometry.geom_type.value_counts().to_dict())
            print("Columns:", list(gdf.columns))
            print("\nFirst 3 records:")
            print(gdf.drop(columns="geometry").head(3).to_string(index=False))

        else:
            df = pd.read_csv(path)
            print("Rows:", len(df))
            print("Columns:", list(df.columns))
            print("\nMissing values:")
            print(df.isna().sum().to_string())
            print("\nFirst 3 records:")
            print(df.head(3).to_string(index=False))

    except Exception as e:
        print("ERROR:", repr(e))

print("\n========== AUDIT COMPLETE ==========")
