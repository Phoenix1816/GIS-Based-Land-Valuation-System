
from pathlib import Path
import geopandas as gpd
import pandas as pd

BASE = Path(__file__).resolve().parents[2]

GPKG_INPUT = BASE / "outputs/gis/value_points.gpkg"
REGRESSION = BASE / "outputs/gis/regression_dataset_complete.csv"

GPKG_OUTPUT = BASE / "outputs/gis/value_points_complete.gpkg"
CSV_OUTPUT = BASE / "outputs/gis/value_points.csv"

if GPKG_OUTPUT.exists() or CSV_OUTPUT.exists():
    raise FileExistsError("Çıktılardan biri zaten mevcut. Üzerine yazılmadı.")

points = gpd.read_file(GPKG_INPUT)
regression = pd.read_csv(REGRESSION)

for name, df in [("GeoPackage", points), ("Regression", regression)]:
    if df["listing_id"].duplicated().any():
        raise ValueError(f"{name}: Tekrarlanan listing_id bulundu.")

if set(points["listing_id"]) != set(regression["listing_id"]):
    raise ValueError("GeoPackage ve regression ID'leri eşleşmiyor.")

# GeoPackage'te olmayan feature sütunlarını al.
new_columns = [
    c for c in regression.columns
    if c not in points.columns and c != "geometry"
]

features = regression[["listing_id"] + new_columns]

complete = points.merge(
    features,
    on="listing_id",
    how="left",
    validate="one_to_one"
)

if len(complete) != 157:
    raise ValueError("Kayıt sayısı beklenen 157 değil.")

if complete[new_columns].isna().any().any():
    raise ValueError("Yeni feature sütunlarında eksik değer var.")

if complete.crs != points.crs:
    raise ValueError("CRS değişmiş.")

complete.to_file(
    GPKG_OUTPUT,
    layer="value_points_complete",
    driver="GPKG"
)

# CSV'de geometri yerine koordinatları koru.
csv_data = pd.DataFrame(complete.drop(columns="geometry"))
csv_data.to_csv(CSV_OUTPUT, index=False, encoding="utf-8-sig")

print("İŞLEM BAŞARILI")
print("Kayıt:", len(complete))
print("Toplam sütun:", len(complete.columns))
print("Eklenen feature:", len(new_columns))
print("CRS:", complete.crs)
print("GeoPackage:", GPKG_OUTPUT)
print("CSV:", CSV_OUTPUT)
