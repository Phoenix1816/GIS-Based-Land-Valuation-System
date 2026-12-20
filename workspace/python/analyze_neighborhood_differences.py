
from pathlib import Path
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[2]
GIS_DIR = PROJECT_DIR / "outputs" / "gis"

INPUT = GIS_DIR / "cadastral_validation_report.csv"
OUTPUT = GIS_DIR / "neighborhood_difference_groups.csv"

df = pd.read_csv(INPUT)

diff = df[
    df["validation_status"] ==
    "ADA_PARSEL_MATCH_NEIGHBORHOOD_DIFF"
].copy()

# Count repeated neighborhood-name pairs.
groups = (
    diff.groupby(
        ["spatial_neighborhood", "cadastral_neighborhood"],
        dropna=False
    )
    .agg(
        record_count=("listing_id", "count"),
        distinct_listings=("listing_no", "nunique"),
        ada_values=("spatial_ada", "nunique")
    )
    .reset_index()
    .sort_values("record_count", ascending=False)
)

groups.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== NEIGHBORHOOD PAIR GROUPS ==========")
print(groups.to_string(index=False))

print("\nTotal difference records:", len(diff))
print("Distinct neighborhood pairs:", len(groups))
print("Output:", OUTPUT)
