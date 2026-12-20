
from pathlib import Path
import pandas as pd
import importlib.util

BASE = Path(__file__).resolve().parents[2]
DATA_PATH = BASE / "outputs" / "models" / "model_dataset_enriched.csv"
OUT = BASE / "outputs" / "models"

df = pd.read_csv(DATA_PATH)

print("\n========== MODEL PREPARATION AUDIT ==========")

# 1. Hedef değişken
target = "unit_tl_m2"

print("\n--- TARGET DISTRIBUTION ---")
print(df[target].describe(percentiles=[0.05, 0.25, 0.50, 0.75, 0.95]))

print("\nTarget quantiles:")
print(df[target].quantile(
    [0, 0.05, 0.25, 0.50, 0.75, 0.95, 1]
))

# 2. Tekrarlanan ilan numaraları
print("\n--- DUPLICATE LISTING NUMBERS ---")
duplicates = df[df.duplicated("listing_no", keep=False)].sort_values(
    "listing_no"
)

if duplicates.empty:
    print("No duplicates.")
else:
    print(
        duplicates[
            ["listing_id", "listing_no", "unit_tl_m2", "neighborhood"]
        ].to_string(index=False)
    )

# 3. Eksik değer oranları
print("\n--- MISSING VALUE REPORT ---")
missing = pd.DataFrame({
    "column": df.columns,
    "missing_count": df.isna().sum().values,
    "missing_percent": (df.isna().mean() * 100).round(2).values
})

missing = missing.sort_values("missing_percent", ascending=False)
print(missing.to_string(index=False))

missing.to_csv(
    OUT / "model_missing_value_audit.csv",
    index=False,
    encoding="utf-8-sig"
)

# 4. Aykırı değer kontrolü
print("\n--- TARGET OUTLIERS (IQR) ---")
q1 = df[target].quantile(0.25)
q3 = df[target].quantile(0.75)
iqr = q3 - q1

lower = q1 - 1.5 * iqr
upper = q3 + 1.5 * iqr

outliers = df[
    (df[target] < lower) | (df[target] > upper)
]

print("Lower bound:", lower)
print("Upper bound:", upper)
print("Potential outlier count:", len(outliers))

if not outliers.empty:
    print(
        outliers[
            ["listing_id", "listing_no", "area_m2", "unit_tl_m2"]
        ].to_string(index=False)
    )

# 5. Model kütüphaneleri
print("\n--- INSTALLED ML LIBRARIES ---")

libraries = [
    "sklearn",
    "xgboost",
    "lightgbm",
    "shap",
    "libpysal",
    "esda",
]

for lib in libraries:
    installed = importlib.util.find_spec(lib) is not None
    print(f"{lib}: {'INSTALLED' if installed else 'NOT INSTALLED'}")

# 6. Model girdisi olarak düşünülebilecek alanlar
candidate_features = [
    "area_m2",
    "zoning_status",
    "property_type",
    "emsal",
    "gabari",
    "title_deed",
    "neighborhood",
    "latitude",
    "longitude",
    "parcel_alan_m2",
    "parcel_area_m2_calc",
    "parcel_nitelik",
    "parcel_mevkii",
    "match_type",
    "has_parcel_match",
    "has_cadastral_record",
]

print("\n--- CANDIDATE FEATURE AVAILABILITY ---")

for col in candidate_features:
    if col not in df.columns:
        print(f"{col}: COLUMN NOT FOUND")
        continue

    non_null = int(df[col].notna().sum())
    unique = int(df[col].nunique(dropna=True))
    print(
        f"{col}: {non_null}/ {len(df)} non-null, "
        f"{unique} unique values"
    )

print("\n--- DATASET SUMMARY ---")
print("Rows:", len(df))
print("Unique listing IDs:", df["listing_id"].nunique())
print("Unique listing numbers:", df["listing_no"].nunique())
print("Target missing:", df[target].isna().sum())
print("Target non-positive:", (df[target] <= 0).sum())

print("\nAUDIT COMPLETED.")
