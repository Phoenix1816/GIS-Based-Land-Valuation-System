
from pathlib import Path
import json
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FEATURE_DIR = PROJECT_ROOT / "outputs" / "features"

INPUT_FILES = {
    "sentinel2": "sentinel2_features.csv",
    "viirs": "viirs_features.csv",
    "dem": "dem_terrain_features.csv",
    "osm": "osm_accessibility_features.csv",
    "dynamic_world": "dynamic_world_features.csv",
}

OUTPUT_CSV = FEATURE_DIR / "environmental_features_merged.csv"
OUTPUT_REPORT = FEATURE_DIR / "feature_merge_report.json"


def load_feature(name, filename):
    path = FEATURE_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    df = pd.read_csv(path, dtype={"listing_id": str})

    if "listing_id" not in df.columns:
        raise ValueError(f"{filename}: listing_id column missing.")

    if df["listing_id"].duplicated().any():
        duplicates = df.loc[
            df["listing_id"].duplicated(),
            "listing_id"
        ].tolist()
        raise ValueError(
            f"{filename}: duplicate listing IDs: {duplicates[:10]}"
        )

    if df["listing_id"].isna().any():
        raise ValueError(f"{filename}: null listing_id detected.")

    print(
        f"{name}: {len(df)} rows, "
        f"{len(df.columns) - 1} feature columns"
    )

    return df


print("[1/5] Loading feature tables...")

tables = {}

for name, filename in INPUT_FILES.items():
    tables[name] = load_feature(name, filename)


print("\n[2/5] Checking listing ID consistency...")

reference_ids = set(tables["sentinel2"]["listing_id"])

for name, df in tables.items():
    current_ids = set(df["listing_id"])

    missing = reference_ids - current_ids
    extra = current_ids - reference_ids

    print(
        f"{name}: missing={len(missing)}, "
        f"extra={len(extra)}"
    )

    if missing or extra:
        raise ValueError(
            f"Listing ID mismatch in {name}. "
            "Merge stopped to avoid silent data loss."
        )


print("\n[3/5] Merging feature tables...")

merged = tables["sentinel2"].copy()

for name in ["viirs", "dem", "osm", "dynamic_world"]:
    merged = merged.merge(
        tables[name],
        on="listing_id",
        how="inner",
        validate="one_to_one"
    )

if merged["listing_id"].duplicated().any():
    raise ValueError("Duplicate IDs after merge.")

print(f"Merged rows: {len(merged)}")
print(f"Total columns: {len(merged.columns)}")


print("\n[4/5] Validating merged dataset...")

feature_columns = [
    column for column in merged.columns
    if column != "listing_id"
]

missing_values = merged[feature_columns].isna().sum()

missing_summary = {
    column: int(count)
    for column, count in missing_values.items()
    if count > 0
}

print(f"Missing feature cells: {int(missing_values.sum())}")
print(f"Columns with missing values: {len(missing_summary)}")

print("\nFeature groups:")
for name, df in tables.items():
    print(f"{name}: {len(df.columns) - 1} features")

print("\n[5/5] Saving merged dataset...")

merged.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

report = {
    "dataset": "Environmental and Accessibility Features",
    "listing_count": len(merged),
    "total_columns": len(merged.columns),
    "feature_count": len(feature_columns),
    "feature_groups": {
        name: len(df.columns) - 1
        for name, df in tables.items()
    },
    "missing_feature_cells": int(missing_values.sum()),
    "columns_with_missing_values": missing_summary,
    "listing_ids_unique": bool(
        merged["listing_id"].is_unique
    ),
    "source_files": list(INPUT_FILES.values()),
    "output": str(OUTPUT_CSV),
    "source_files_modified": False
}

with open(OUTPUT_REPORT, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4, ensure_ascii=False)

print("\n" + "=" * 55)
print("FEATURE INTEGRATION COMPLETE")
print("=" * 55)
print(f"Listings: {len(merged)}")
print(f"Features: {len(feature_columns)}")
print(f"Total columns: {len(merged.columns)}")
print(f"Missing cells: {int(missing_values.sum())}")
print(f"Output: {OUTPUT_CSV}")
print(f"Report: {OUTPUT_REPORT}")
