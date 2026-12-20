
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parents[2]

REGRESSION = BASE / "outputs/gis/regression_dataset.csv"
ENVIRONMENT = BASE / "outputs/features/environmental_features_merged.csv"
OUTPUT = BASE / "outputs/gis/regression_dataset_complete.csv"

base = pd.read_csv(REGRESSION)
environment = pd.read_csv(ENVIRONMENT)

for name, data in [
    ("Regression", base),
    ("Environment", environment)
]:
    if "listing_id" not in data.columns:
        raise ValueError(f"{name}: listing_id bulunamadı.")
    if data["listing_id"].duplicated().any():
        raise ValueError(f"{name}: Tekrarlanan listing_id var.")

base_ids = set(base["listing_id"])
env_ids = set(environment["listing_id"])

if base_ids != env_ids:
    raise ValueError(
        f"ID eşleşmiyor. Regression: {len(base_ids)}, "
        f"Environment: {len(env_ids)}"
    )

overlap = (
    set(base.columns) & set(environment.columns)
) - {"listing_id"}

if overlap:
    raise ValueError(f"Çakışan kolonlar: {overlap}")

result = base.merge(
    environment,
    on="listing_id",
    how="inner",
    validate="one_to_one"
)

# PDF'deki x ve y isimlerini de sağla.
result["x"] = result["projected_x"]
result["y"] = result["projected_y"]

if len(result) != len(base):
    raise ValueError("Kayıt sayısı değişti.")

if result["unit_tl_m2"].isna().any():
    raise ValueError("Hedef değişkende eksik değer var.")

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

if OUTPUT.exists():
    raise FileExistsError(
        f"Dosya zaten var, üzerine yazılmadı: {OUTPUT}"
    )

result.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

print("\nBİRLEŞTİRME BAŞARILI")
print("Kayıt:", len(result))
print("Toplam kolon:", len(result.columns))
print("Çevresel feature:", len(environment.columns) - 1)
print("Eksik hedef:", result["unit_tl_m2"].isna().sum())
print("Çıktı:", OUTPUT)
