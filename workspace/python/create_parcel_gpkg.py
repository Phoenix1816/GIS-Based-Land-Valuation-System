
from pathlib import Path
import zipfile
import hashlib
import json

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape
from shapely.validation import explain_validity


# ==================================================
# PROJECT PATHS
# ==================================================

PROJECT_DIR = Path(__file__).resolve().parents[2]

ZIP_FILE = PROJECT_DIR / "source_readonly" / "GIS JSON(2).zip"
OUTPUT_DIR = PROJECT_DIR / "outputs" / "gis"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "parcel_boundaries.gpkg"

# Kaynak GeoJSON'larda CRS tanımlı değil.
# Koordinat aralığı ve çalışma alanına göre WGS84
# varsayımı kullanılıyor. Bu varsayım raporlanır.
SOURCE_CRS = "EPSG:4326"
TARGET_CRS = "EPSG:32636"


def extract_features(data):
    if data.get("type") == "FeatureCollection":
        return data.get("features", [])

    if data.get("type") == "Feature":
        return [data]

    return [{
        "type": "Feature",
        "properties": {},
        "geometry": data
    }]


def normalize_property(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)

    return value


def main():

    print("=" * 60)
    print("PARCEL GEOPACKAGE GENERATION")
    print("=" * 60)

    if not ZIP_FILE.exists():
        raise FileNotFoundError(f"ZIP bulunamadı: {ZIP_FILE}")

    # Aynı SHA-256 içeriğine sahip dosyaları tekilleştir.
    unique_files = {}

    with zipfile.ZipFile(ZIP_FILE, "r") as archive:

        files = [
            item for item in archive.infolist()
            if not item.is_dir()
            and item.filename.lower().endswith(".geojson")
        ]

        print("Bulunan dosya:", len(files))

        for item in files:

            raw = archive.read(item)
            file_hash = hashlib.sha256(raw).hexdigest()

            if file_hash not in unique_files:
                unique_files[file_hash] = {
                    "raw": raw,
                    "filenames": []
                }

            unique_files[file_hash]["filenames"].append(
                item.filename
            )

    print("Benzersiz içerik:", len(unique_files))

    records = []

    # ==================================================
    # READ UNIQUE GEOJSON CONTENTS
    # ==================================================

    for index, (file_hash, item) in enumerate(
        unique_files.items(), start=1
    ):

        data = json.loads(item["raw"].decode("utf-8-sig"))

        features = extract_features(data)

        for feature_index, feature in enumerate(features):

            geometry_data = feature.get("geometry")

            if not geometry_data:
                print("[SKIP] Geometrisi olmayan feature:",
                      item["filenames"][0])
                continue

            geom = shape(geometry_data)

            if geom.is_empty:
                print("[SKIP] Boş geometri:",
                      item["filenames"][0])
                continue

            props = feature.get("properties") or {}

            record = {
                key: normalize_property(value)
                for key, value in props.items()
            }

            record.update({
                "source_file": item["filenames"][0],
                "source_files": " | ".join(item["filenames"]),
                "source_file_count": len(item["filenames"]),
                "source_sha256": file_hash,
                "feature_index": feature_index,
                "geometry_type": geom.geom_type,
                "geometry_valid": geom.is_valid,
                "geometry_issue": (
                    "Valid"
                    if geom.is_valid
                    else explain_validity(geom)
                ),
                "source_crs_assumption": SOURCE_CRS,
                "geometry": geom
            })

            records.append(record)

        print(f"[{index}/{len(unique_files)}] "
              f"{item['filenames'][0]}")

    if not records:
        raise RuntimeError("Aktarılabilecek geometri bulunamadı.")

    # ==================================================
    # BUILD GEODATAFRAME
    # ==================================================

    gdf = gpd.GeoDataFrame(
        records,
        geometry="geometry",
        crs=SOURCE_CRS
    )

    # Ankara çalışma alanı için koordinat aralığı kontrolü.
    bounds = gdf.total_bounds
    min_x, min_y, max_x, max_y = bounds

    if not (
        25 <= min_x <= 45
        and 25 <= max_x <= 45
        and 30 <= min_y <= 45
        and 30 <= max_y <= 45
    ):
        raise ValueError(
            "Koordinatlar beklenen Türkiye boylam/enlem "
            "aralığında değil. CRS varsayımı doğrulanmalı."
        )

    print("\nKaynak CRS:", SOURCE_CRS)
    print("Hedef CRS:", TARGET_CRS)

    # ==================================================
    # PROJECT TO UTM 36N
    # ==================================================

    projected = gdf.to_crs(TARGET_CRS)

    # Alanı yalnızca türetilmiş katmanda hesapla.
    projected["area_m2_calc"] = projected.geometry.area

    # ==================================================
    # EXPORT
    # ==================================================

    if OUTPUT_FILE.exists():
        OUTPUT_FILE.unlink()

    projected.to_file(
        OUTPUT_FILE,
        layer="parcel_boundaries",
        driver="GPKG",
        engine="pyogrio"
    )

    # ==================================================
    # VERIFY OUTPUT
    # ==================================================

    check = gpd.read_file(
        OUTPUT_FILE,
        layer="parcel_boundaries",
        engine="pyogrio"
    )

    valid_count = int(check["geometry_valid"].sum())
    invalid_count = len(check) - valid_count

    summary = f"""
PARCEL GEOPACKAGE SUMMARY
=========================

Input GeoJSON files: {len(files)}
Unique file contents: {len(unique_files)}
Output features: {len(check)}

Source CRS assumption: {SOURCE_CRS}
Target CRS: {TARGET_CRS}

Valid geometries: {valid_count}
Invalid geometries: {invalid_count}

Output file:
{OUTPUT_FILE}

Source ZIP modified: NO
SQLite database accessed: NO
Source geometries repaired: NO
"""

    summary_path = OUTPUT_DIR / "parcel_gpkg_summary.txt"
    summary_path.write_text(summary, encoding="utf-8")

    print("\n" + summary)
    print("GEOPACKAGE CREATED AND VERIFIED.")


if __name__ == "__main__":
    main()
