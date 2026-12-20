
from pathlib import Path
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[2]
GIS_DIR = PROJECT_DIR / "outputs" / "gis"

INPUT = GIS_DIR / "neighborhood_difference_groups.csv"
OUTPUT = GIS_DIR / "neighborhood_mapping_review.csv"

df = pd.read_csv(INPUT)

df["mapping_type"] = "UNCLASSIFIED"
df["mapping_status"] = "REVIEW_REQUIRED"
df["evidence"] = ""

# Clear spelling variants can be flagged for review,
# but are not automatically confirmed.
spelling_candidates = {
    ("Hallaçlı", "Halaçlı Mahallesi"),
}

for index, row in df.iterrows():
    pair = (
        row["spatial_neighborhood"],
        row["cadastral_neighborhood"]
    )

    if pair in spelling_candidates:
        df.at[index, "mapping_type"] = "POSSIBLE_SPELLING_VARIANT"
        df.at[index, "evidence"] = (
            "Name similarity; official equivalence not verified."
        )

    elif "-İmar" in str(row["spatial_neighborhood"]) or \
         "(İmar)" in str(row["spatial_neighborhood"]):
        df.at[index, "mapping_type"] = "IMAR_AREA_OR_LOCAL_NAME"
        df.at[index, "evidence"] = (
            "Listing-side name includes an imar-area label."
        )

    else:
        df.at[index, "mapping_type"] = "LOCAL_NAME_OR_LOCATION"
        df.at[index, "evidence"] = (
            "Possible local name, mevkii or neighborhood difference."
        )

df.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

print(df.to_string(index=False))
print("\nOUTPUT:", OUTPUT)
print("SOURCE DATA MODIFIED: NO")
