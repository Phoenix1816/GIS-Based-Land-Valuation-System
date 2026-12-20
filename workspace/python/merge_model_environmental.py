
from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

MODEL_INPUT = ROOT / "outputs/models/model_dataset_enriched.csv"
FEATURE_INPUT = ROOT / "outputs/features/environmental_features_merged.csv"

OUTPUT_DIR = ROOT / "outputs/models"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "model_dataset_with_environmental_features.csv"
OUTPUT_REPORT = OUTPUT_DIR / "environmental_model_dataset_report.json"


print("[1/5] Reading original model dataset...")

model_df = pd.read_csv(
    MODEL_INPUT,
    dtype={"listing_id": str}
)

print(f"Original model records: {len(model_df)}")


print("\n[2/5] Reading environmental features...")

environment_df = pd.read_csv(
    FEATURE_INPUT,
    dtype={"listing_id": str}
)

print(f"Environmental records: {len(environment_df)}")


# --------------------------------------------------
# VALIDATION
# --------------------------------------------------

print("\n[3/5] Validating keys and columns...")

for name, df in [
    ("model dataset", model_df),
    ("environmental features", environment_df)
]:
    if "listing_id" not in df.columns:
        raise ValueError(f"{name}: listing_id missing.")

    if df["listing_id"].isna().any():
        raise ValueError(f"{name}: null listing_id found.")

    if df["listing_id"].duplicated().any():
        raise ValueError(f"{name}: duplicate listing_id found.")

if "unit_tl_m2" not in model_df.columns:
    raise ValueError("Target unit_tl_m2 not found.")

model_ids = set(model_df["listing_id"])
environment_ids = set(environment_df["listing_id"])

missing = model_ids - environment_ids
extra = environment_ids - model_ids

print(f"Missing environmental IDs: {len(missing)}")
print(f"Extra environmental IDs: {len(extra)}")

if missing or extra:
    raise ValueError(
        "Listing ID mismatch. Merge stopped."
    )

overlapping_columns = (
    set(model_df.columns)
    & set(environment_df.columns)
) - {"listing_id"}

if overlapping_columns:
    raise ValueError(
        f"Overlapping columns detected: {overlapping_columns}"
    )


# --------------------------------------------------
# MERGE
# --------------------------------------------------

print("\n[4/5] Merging datasets...")

merged = model_df.merge(
    environment_df,
    on="listing_id",
    how="left",
    validate="one_to_one"
)

if len(merged) != len(model_df):
    raise ValueError("Unexpected row count after merge.")

if merged["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing IDs after merge.")

environment_columns = [
    column for column in environment_df.columns
    if column != "listing_id"
]

missing_values = merged[environment_columns].isna().sum()

missing_summary = {
    column: int(value)
    for column, value in missing_values.items()
    if value > 0
}

print(f"Final rows: {len(merged)}")
print(f"Final columns: {len(merged.columns)}")
print(f"Environmental features: {len(environment_columns)}")
print(f"Missing environmental cells: {int(missing_values.sum())}")


# --------------------------------------------------
# SAVE
# --------------------------------------------------

print("\n[5/5] Saving new model dataset...")

merged.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

report = {
    "source_model_dataset": str(MODEL_INPUT),
    "source_environmental_features": str(FEATURE_INPUT),
    "output": str(OUTPUT_CSV),
    "record_count": len(merged),
    "column_count": len(merged.columns),
    "environmental_feature_count": len(environment_columns),
    "target": "unit_tl_m2",
    "listing_id_unique": bool(merged["listing_id"].is_unique),
    "environmental_missing_cells": int(missing_values.sum()),
    "environmental_missing_columns": missing_summary,
    "source_files_modified": False
}

with open(OUTPUT_REPORT, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4, ensure_ascii=False)

print("\n" + "=" * 55)
print("MODEL DATASET INTEGRATION COMPLETE")
print("=" * 55)
print(f"Records: {len(merged)}")
print(f"Columns: {len(merged.columns)}")
print(f"Environmental features: {len(environment_columns)}")
print(f"Missing environmental cells: {int(missing_values.sum())}")
print(f"Output: {OUTPUT_CSV}")
print(f"Report: {OUTPUT_REPORT}")
