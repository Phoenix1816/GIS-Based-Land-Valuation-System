
from pathlib import Path
import pandas as pd
import geopandas as gpd

BASE = Path(__file__).resolve().parents[2]
GIS = BASE / "outputs" / "gis"
OUT = BASE / "outputs" / "models"

OUT.mkdir(parents=True, exist_ok=True)

CSV_PATH = GIS / "regression_dataset.csv"
GPKG_PATH = GIS / "value_points_matched.gpkg"
VALIDATION_PATH = GIS / "cadastral_validation_report.csv"

OUTPUT_DATA = OUT / "model_dataset_enriched.csv"
OUTPUT_QUALITY = OUT / "model_dataset_quality.csv"
OUTPUT_DICTIONARY = OUT / "feature_dictionary.md"


def require_file(path):
    if not path.exists():
        raise FileNotFoundError(f"Dosya bulunamadı: {path}")


for path in [CSV_PATH, GPKG_PATH, VALIDATION_PATH]:
    require_file(path)


print("Kaynaklar okunuyor...")

# Kaynak dosyalar yalnızca okunur.
listings = pd.read_csv(CSV_PATH)
spatial = gpd.read_file(GPKG_PATH)
validation = pd.read_csv(VALIDATION_PATH)

# Anahtar kontrolleri
for name, df in [
    ("listings", listings),
    ("spatial", spatial),
    ("validation", validation),
]:
    if "listing_id" not in df.columns:
        raise ValueError(f"{name} içinde listing_id bulunamadı.")

    if df["listing_id"].duplicated().any():
        raise ValueError(
            f"{name} içinde tekrarlanan listing_id var. "
            "Birleştirme durduruldu."
        )

# Spatial dosyasından yalnızca gerekli parsel alanlarını al.
spatial_columns = [
    "listing_id",
    "match_type",
    "match_count",
    "parcel_mahalle",
    "parcel_ada",
    "parcel_parsel",
    "parcel_pafta",
    "parcel_mevkii",
    "parcel_nitelik",
    "parcel_alan_m2",
    "parcel_area_m2_calc",
    "parcel_geometry_valid",
    "parcel_geometry_type",
]

spatial_columns = [
    c for c in spatial_columns if c in spatial.columns
]

spatial_data = spatial[spatial_columns].copy()

# Kadastro doğrulama raporundan gerekli alanlar.
validation_columns = [
    "listing_id",
    "spatial_neighborhood",
    "spatial_ada",
    "spatial_parsel",
    "cadastral_record_count",
    "cadastral_neighborhood",
    "cadastral_ada",
    "cadastral_parsel",
    "cadastral_resolution_status",
    "validation_status",
]

validation_columns = [
    c for c in validation_columns if c in validation.columns
]

validation_data = validation[validation_columns].copy()

print("Veriler listing_id üzerinden birleştiriliyor...")

# Her iki birleştirme de bire bir olmalı.
merged = listings.merge(
    spatial_data,
    on="listing_id",
    how="left",
    validate="one_to_one",
)

merged = merged.merge(
    validation_data,
    on="listing_id",
    how="left",
    validate="one_to_one",
)

# Kayıt sayısı ve kimlik bütünlüğü kontrolü.
if len(merged) != len(listings):
    raise RuntimeError("Birleştirme sonrasında kayıt sayısı değişti.")

if merged["listing_id"].duplicated().any():
    raise RuntimeError("Birleştirme sonrasında listing_id tekrarlandı.")

# Eşleşme bayrakları.
merged["has_parcel_match"] = (
    merged["match_type"].fillna("unmatched") != "unmatched"
).astype(int)

merged["has_cadastral_record"] = (
    pd.to_numeric(
        merged["cadastral_record_count"], errors="coerce"
    ).fillna(0) > 0
).astype(int)

# Parsel alanlarını sayısal hale getir.
for col in [
    "area_m2",
    "parcel_alan_m2",
    "parcel_area_m2_calc",
    "unit_tl_m2",
    "price_tl",
]:
    if col in merged.columns:
        merged[col] = pd.to_numeric(
            merged[col], errors="coerce"
        )

# İlan alanı ile parsel alanı arasındaki fark.
# Bu alan yalnızca karşılaştırma amacıyla türetilir.
valid_area = (
    merged["area_m2"].notna()
    & (merged["area_m2"] > 0)
)

merged["parcel_declared_area_difference_pct"] = pd.NA
if "parcel_alan_m2" in merged.columns:
    valid_declared = valid_area & merged["parcel_alan_m2"].notna()
    merged.loc[
        valid_declared,
        "parcel_declared_area_difference_pct"
    ] = (
        (
            merged.loc[valid_declared, "parcel_alan_m2"]
            - merged.loc[valid_declared, "area_m2"]
        )
        / merged.loc[valid_declared, "area_m2"]
    ) * 100

merged["parcel_geometry_area_difference_pct"] = pd.NA
if "parcel_area_m2_calc" in merged.columns:
    valid_geometry = valid_area & merged["parcel_area_m2_calc"].notna()
    merged.loc[
        valid_geometry,
        "parcel_geometry_area_difference_pct"
    ] = (
        (
            merged.loc[valid_geometry, "parcel_area_m2_calc"]
            - merged.loc[valid_geometry, "area_m2"]
        )
        / merged.loc[valid_geometry, "area_m2"]
    ) * 100

# Hedef değişkenin geçerliliğini işaretle.
merged["target_valid"] = (
    merged["unit_tl_m2"].notna()
    & (merged["unit_tl_m2"] > 0)
).astype(int)

# Kaynak ve doğrulama alanlarının anlamını koru.
merged["neighborhood_source_note"] = (
    "Original source labels preserved; official equivalence not assumed."
)

# Ana veri seti.
merged.to_csv(
    OUTPUT_DATA,
    index=False,
    encoding="utf-8-sig"
)

# Veri kalitesi raporu.
quality = pd.DataFrame({
    "column": merged.columns,
    "data_type": [
        str(merged[c].dtype) for c in merged.columns
    ],
    "missing_count": [
        int(merged[c].isna().sum()) for c in merged.columns
    ],
    "missing_percent": [
        round(merged[c].isna().mean() * 100, 2)
        for c in merged.columns
    ],
    "unique_values": [
        int(merged[c].nunique(dropna=True))
        for c in merged.columns
    ],
})

quality.to_csv(
    OUTPUT_QUALITY,
    index=False,
    encoding="utf-8-sig"
)

# Alan sözlüğü.
dictionary = """# Model Dataset - Feature Dictionary

## General
This dataset combines listing records, parcel spatial attributes,
and cadastral validation results.

Original SQLite and GeoJSON source files were not modified.

## Target
- `unit_tl_m2`: Listing price per square meter (TL/m²).
  This is the prediction target.

## Listing attributes
- `area_m2`: Advertised land area.
- `zoning_status`: Advertised zoning status.
- `property_type`: Advertised property type.
- `emsal`: Advertised floor-area ratio, if available.
- `gabari`: Advertised building height, if available.
- `title_deed`: Advertised title deed type.
- `listed_by`: Listing publisher, if available.
- `neighborhood`: Original neighborhood label from listing data.

## Parcel attributes
- `parcel_mahalle`: Neighborhood label in parcel GeoJSON.
- `parcel_ada`: Parcel block identifier.
- `parcel_parsel`: Parcel identifier.
- `parcel_alan_m2`: Area attribute from source GeoJSON.
- `parcel_area_m2_calc`: Area calculated from projected geometry.
- `parcel_nitelik`: Parcel land-use/quality description.
- `parcel_mevkii`: Local area or location description.

## Spatial and cadastral validation
- `match_type`: Spatial point-to-polygon match result.
- `match_count`: Number of intersecting parcel features.
- `spatial_neighborhood`: Neighborhood label from spatial validation.
- `cadastral_neighborhood`: Neighborhood label in cadastral records.
- `validation_status`: Cadastral validation result.
- `has_parcel_match`: 1 if a parcel spatial match exists.
- `has_cadastral_record`: 1 if a cadastral record exists.

## Derived quality attributes
- `parcel_declared_area_difference_pct`: Percentage difference
  between advertised area and source parcel area.
- `parcel_geometry_area_difference_pct`: Percentage difference
  between advertised area and calculated polygon area.
- `target_valid`: 1 if unit price is positive and available.

## Important limitations
- Original neighborhood labels are preserved.
- Local names and official neighborhood names are not assumed equivalent.
- Missing values are not automatically imputed.
- Spatial matching does not constitute official cadastral confirmation.
- Listing price is an asking price, not a verified transaction price.
- `price_tl`, listing identifiers, URLs, and target-derived fields
  must not be used as model predictors.
"""

OUTPUT_DICTIONARY.write_text(
    dictionary,
    encoding="utf-8"
)

print("\n========== MODEL DATASET RESULT ==========")
print("Original listing rows:", len(listings))
print("Final dataset rows:", len(merged))
print("Unique listing IDs:", merged["listing_id"].nunique())
print("Parcel matched:", int(merged["has_parcel_match"].sum()))
print("Cadastral records:", int(merged["has_cadastral_record"].sum()))
print("Valid targets:", int(merged["target_valid"].sum()))

print("\nValidation status:")
print(merged["validation_status"].value_counts(dropna=False))

print("\nOUTPUTS:")
print(OUTPUT_DATA)
print(OUTPUT_QUALITY)
print(OUTPUT_DICTIONARY)

print("\nSOURCE DATABASE MODIFIED: NO")
print("SOURCE ZIP MODIFIED: NO")
print("SOURCE GEOPACKAGES MODIFIED: NO")
print("MODEL DATASET CREATED.")
