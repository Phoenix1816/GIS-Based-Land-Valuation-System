
from __future__ import annotations

import csv
import hashlib
import json
import zipfile

from pathlib import Path
from datetime import datetime, timezone

import geopandas as gpd
from shapely.geometry import shape
from shapely.validation import explain_validity


# ============================================================
# 1. PROJECT PATHS
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parents[2]

SOURCE_DIR = PROJECT_DIR / "source_readonly"
OUTPUT_DIR = PROJECT_DIR / "outputs" / "gis"

ZIP_FILE = SOURCE_DIR / "GIS JSON(2).zip"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. CSV WRITER
# ============================================================

def write_csv(filename, rows):

    if not rows:
        print(f"[WARNING] {filename}: Veri bulunamadı.")
        return

    output_path = OUTPUT_DIR / filename

    fieldnames = list(rows[0].keys())

    with open(
        output_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(rows)

    print(f"[CREATED] {output_path}")


# ============================================================
# 3. GEOJSON FEATURE READER
# ============================================================

def extract_features(data):

    if data.get("type") == "FeatureCollection":
        return data.get("features", [])

    if data.get("type") == "Feature":
        return [data]

    # Standalone geometry
    return [{
        "type": "Feature",
        "properties": {},
        "geometry": data
    }]


# ============================================================
# 4. MAIN AUDIT
# ============================================================

def main():

    print("=" * 60)
    print("GIS PROJECT - GEOJSON AUDIT")
    print("=" * 60)

    print("Project:", PROJECT_DIR)
    print("Source:", ZIP_FILE)
    print("Output:", OUTPUT_DIR)

    if not ZIP_FILE.exists():
        raise FileNotFoundError(
            f"ZIP bulunamadı: {ZIP_FILE}\n"
            "Dosya adını ve source_readonly klasörünü kontrol et."
        )

    inventory = []
    geometry_quality = []
    duplicate_report = []
    crs_report = []
    read_errors = []

    hashes = {}

    total_files = 0
    total_features = 0
    valid_geometries = 0
    invalid_geometries = 0

    # --------------------------------------------------------
    # ZIP IS READ-ONLY
    # --------------------------------------------------------

    with zipfile.ZipFile(ZIP_FILE, "r") as archive:

        geojson_files = [
            item for item in archive.infolist()
            if not item.is_dir()
            and item.filename.lower().endswith(".geojson")
        ]

        print(f"\nGeoJSON files found: {len(geojson_files)}")

        for index, item in enumerate(geojson_files, start=1):

            filename = item.filename
            total_files += 1

            print(
                f"[{index}/{len(geojson_files)}] "
                f"Inspecting: {filename}"
            )

            try:

                raw_bytes = archive.read(item)
                file_hash = hashlib.sha256(raw_bytes).hexdigest()

                hashes.setdefault(file_hash, []).append(filename)

                data = json.loads(raw_bytes.decode("utf-8-sig"))

                features = extract_features(data)

                feature_count = len(features)
                total_features += feature_count

                declared_crs = data.get("crs")

                file_geometry_types = set()
                file_valid = 0
                file_invalid = 0

                all_bounds = []

                for feature_index, feature in enumerate(features):

                    geometry_data = feature.get("geometry")

                    if not geometry_data:
                        geometry_quality.append({
                            "filename": filename,
                            "feature_index": feature_index,
                            "geometry_type": "NULL",
                            "is_valid": False,
                            "validity_reason": "Missing geometry",
                            "min_x": None,
                            "min_y": None,
                            "max_x": None,
                            "max_y": None
                        })

                        file_invalid += 1
                        invalid_geometries += 1
                        continue

                    geom = shape(geometry_data)

                    geometry_type = geom.geom_type
                    is_valid = geom.is_valid

                    file_geometry_types.add(geometry_type)

                    if is_valid:
                        valid_geometries += 1
                        file_valid += 1
                        validity_reason = "Valid"
                    else:
                        invalid_geometries += 1
                        file_invalid += 1
                        validity_reason = explain_validity(geom)

                    if not geom.is_empty:

                        min_x, min_y, max_x, max_y = geom.bounds

                        all_bounds.append(geom.bounds)

                    else:

                        min_x = min_y = max_x = max_y = None

                    geometry_quality.append({
                        "filename": filename,
                        "feature_index": feature_index,
                        "geometry_type": geometry_type,
                        "is_valid": is_valid,
                        "validity_reason": validity_reason,
                        "min_x": min_x,
                        "min_y": min_y,
                        "max_x": max_x,
                        "max_y": max_y
                    })

                # ------------------------------------------------
                # FILE BOUNDS
                # ------------------------------------------------

                if all_bounds:

                    min_x = min(b[0] for b in all_bounds)
                    min_y = min(b[1] for b in all_bounds)
                    max_x = max(b[2] for b in all_bounds)
                    max_y = max(b[3] for b in all_bounds)

                else:

                    min_x = min_y = max_x = max_y = None

                # ------------------------------------------------
                # COORDINATE RANGE CHECK
                # ------------------------------------------------

                if (
                    min_x is not None
                    and -180 <= min_x <= 180
                    and -180 <= max_x <= 180
                    and -90 <= min_y <= 90
                    and -90 <= max_y <= 90
                ):
                    coordinate_assessment = (
                        "Geographic coordinate range; "
                        "EPSG:4326 is plausible, not confirmed"
                    )
                else:
                    coordinate_assessment = (
                        "Not within longitude/latitude range"
                    )

                geometry_types = ", ".join(
                    sorted(file_geometry_types)
                )

                inventory.append({
                    "filename": filename,
                    "sha256": file_hash,
                    "feature_count": feature_count,
                    "geometry_types": geometry_types,
                    "valid_geometries": file_valid,
                    "invalid_geometries": file_invalid,
                    "file_size_bytes": item.file_size
                })

                crs_report.append({
                    "filename": filename,
                    "declared_crs": json.dumps(
                        declared_crs,
                        ensure_ascii=False
                    ) if declared_crs else "Not declared",
                    "min_x": min_x,
                    "min_y": min_y,
                    "max_x": max_x,
                    "max_y": max_y,
                    "coordinate_assessment": coordinate_assessment
                })

            except Exception as error:

                read_errors.append({
                    "filename": filename,
                    "error": str(error)
                })

                print(f"[ERROR] {filename}: {error}")

    # ========================================================
    # 5. DUPLICATE CONTENT REPORT
    # ========================================================

    for file_hash, filenames in hashes.items():

        if len(filenames) > 1:

            for filename in filenames:

                duplicate_report.append({
                    "sha256": file_hash,
                    "duplicate_count": len(filenames),
                    "filename": filename,
                    "duplicate_group": " | ".join(filenames)
                })

    # ========================================================
    # 6. EXPORT REPORTS
    # ========================================================

    write_csv("geojson_inventory.csv", inventory)

    write_csv("geometry_quality.csv", geometry_quality)

    write_csv("duplicate_report.csv", duplicate_report)

    write_csv("crs_report.csv", crs_report)

    write_csv("read_errors.csv", read_errors)

    # ========================================================
    # 7. SUMMARY
    # ========================================================

    unique_contents = len(hashes)

    duplicate_extra_files = sum(
        len(names) - 1
        for names in hashes.values()
        if len(names) > 1
    )

    summary = f"""
GIS PROJECT - GEOJSON AUDIT SUMMARY
===================================

Audit date:
{datetime.now(timezone.utc).isoformat()}

SOURCE
------
{ZIP_FILE}

OUTPUT
------
{OUTPUT_DIR}

FILE STATISTICS
---------------
Total GeoJSON files: {total_files}
Successfully read files: {total_files - len(read_errors)}
Read errors: {len(read_errors)}

Unique file contents: {unique_contents}
Duplicate extra files: {duplicate_extra_files}

GEOMETRY STATISTICS
-------------------
Total features: {total_features}
Valid geometries: {valid_geometries}
Invalid geometries: {invalid_geometries}

CRS
---
CRS is reported from source metadata when present.
Coordinate ranges are indicative only.
No CRS assignment or transformation was performed.

SOURCE PROTECTION
-----------------
Original ZIP was opened in read-only mode.
No source files were modified.
No geometry repair was performed.
No SQLite database was accessed.

END OF REPORT
"""

    summary_path = OUTPUT_DIR / "gis_audit_summary.txt"

    summary_path.write_text(
        summary,
        encoding="utf-8"
    )

    print("\n" + "=" * 60)
    print(summary)
    print("=" * 60)

    print("\nGEOJSON AUDIT COMPLETED.")


if __name__ == "__main__":
    main()
