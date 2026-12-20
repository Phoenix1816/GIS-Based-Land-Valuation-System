
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

BASE_DATA = ROOT / "outputs/models/model_dataset_enriched.csv"
OSM_DATA = ROOT / "outputs/features/osm_accessibility_features.csv"

OUTPUT = ROOT / "outputs/models/model_dataset_enriched_osm.csv"

print("[1/5] Reading datasets...")

base = pd.read_csv(BASE_DATA)
osm = pd.read_csv(OSM_DATA)

print("[2/5] Validating IDs...")

assert base["listing_id"].is_unique
assert osm["listing_id"].is_unique
assert set(base["listing_id"]) == set(osm["listing_id"])

print("[3/5] Merging OSM features...")

osm_columns = [c for c in osm.columns if c != "listing_id"]

result = base.merge(
    osm,
    on="listing_id",
    how="left",
    validate="one_to_one"
)

for col in osm_columns:
    result[col] = pd.to_numeric(
        result[col], errors="raise"
    ).astype("float64")

print("[4/5] Validating output...")

assert len(result) == len(base) == 157
assert result[osm_columns].notna().all().all()
assert not OUTPUT.exists(), f"Output already exists: {OUTPUT}"

print("[5/5] Saving new dataset...")

result.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

print("\nSUCCESS!")
print("Output:", OUTPUT)
print("Records:", len(result))
print("Original columns:", len(base.columns))
print("New OSM columns:", len(osm_columns))
print("Total columns:", len(result.columns))
print("\nOSM fields:")
print(result[osm_columns].dtypes)
