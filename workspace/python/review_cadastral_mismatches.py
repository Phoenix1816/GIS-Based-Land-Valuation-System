
from pathlib import Path
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[2]
GIS_DIR = PROJECT_DIR / "outputs" / "gis"

INPUT = GIS_DIR / "cadastral_validation_report.csv"
OUTPUT = GIS_DIR / "cadastral_manual_review.csv"

df = pd.read_csv(INPUT)

review_statuses = [
    "ADA_PARSEL_MATCH_NEIGHBORHOOD_DIFF",
    "PARCEL_KEY_MISMATCH",
    "SPATIAL_UNMATCHED",
    "NO_CADASTRAL_RECORD"
]

review = df[
    df["validation_status"].isin(review_statuses)
].copy()

columns = [
    "listing_id",
    "listing_no",
    "spatial_match_type",
    "spatial_neighborhood",
    "spatial_ada",
    "spatial_parsel",
    "cadastral_neighborhood",
    "cadastral_ada",
    "cadastral_parsel",
    "cadastral_resolution_status",
    "validation_status"
]

review = review[columns]

review.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

# Show the 74 neighborhood differences.
different_neighborhood = review[
    review["validation_status"]
    == "ADA_PARSEL_MATCH_NEIGHBORHOOD_DIFF"
]

print("\n========== NEIGHBORHOOD DIFFERENCES ==========")
print("Total:", len(different_neighborhood))

print(
    different_neighborhood[
        [
            "listing_no",
            "spatial_neighborhood",
            "cadastral_neighborhood",
            "spatial_ada",
            "spatial_parsel"
        ]
    ].head(25).to_string(index=False)
)

print("\n========== OTHER PROBLEMS ==========")

print(
    review[
        review["validation_status"] == "PARCEL_KEY_MISMATCH"
    ].to_string(index=False)
)

print("\n========== REVIEW SUMMARY ==========")
print(review["validation_status"].value_counts())

print("\nOUTPUT:", OUTPUT)
print("SOURCE DATA MODIFIED: NO")

