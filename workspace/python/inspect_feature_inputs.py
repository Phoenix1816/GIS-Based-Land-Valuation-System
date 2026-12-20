
from pathlib import Path
import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

files = {
    "value_points": ROOT / "outputs/gis/value_points.gpkg",
    "matched_points": ROOT / "outputs/gis/value_points_matched.gpkg",
    "model_dataset": ROOT / "outputs/models/model_dataset_enriched.csv",
}

for name, path in files.items():
    print(f"\n{'=' * 60}")
    print(name.upper())
    print(f"Path: {path}")
    print(f"Exists: {path.exists()}")

    if not path.exists():
        continue

    if path.suffix == ".gpkg":
        gdf = gpd.read_file(path)
        print("Rows:", len(gdf))
        print("CRS:", gdf.crs)
        print("Columns:", list(gdf.columns))
        print("Bounds:", gdf.total_bounds)
        print(gdf.head(2).to_string())
    else:
        df = pd.read_csv(path)
        print("Rows:", len(df))
        print("Columns:", list(df.columns))
        print(df.head(2).to_string())

print("\nINSPECTION COMPLETE")
