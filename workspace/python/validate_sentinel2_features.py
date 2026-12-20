from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "outputs" / "features" / "sentinel2_features.csv"

df = pd.read_csv(FILE)

print("=" * 50)
print("SENTINEL-2 FEATURE QUALITY CHECK")
print("=" * 50)

print("\n1. Dataset shape:", df.shape)
print("2. Unique listing IDs:", df["listing_id"].nunique())
print("3. Duplicate listing IDs:", df["listing_id"].duplicated().sum())

indices = ["NDVI", "NDBI", "MNDWI"]

print("\n4. Index ranges:")
for col in indices:
    print(
        f"{col}: min={df[col].min():.4f}, "
        f"max={df[col].max():.4f}, "
        f"null={df[col].isna().sum()}"
    )

print("\n5. Missing values:")
print(df.isna().sum())

print("\n6. Valid spectral records:")
print(df["valid_spectral_data"].value_counts(dropna=False))

print("\n7. Duplicate spectral signatures:")
print(
    df.duplicated(
        subset=["NDVI", "NDBI", "MNDWI"],
        keep=False
    ).sum()
)

print("\n8. Summary statistics:")
print(df[indices].describe().round(4))

print("\nQUALITY CHECK COMPLETE")