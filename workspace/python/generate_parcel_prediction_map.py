
from pathlib import Path
import json
import joblib
import pandas as pd
import geopandas as gpd
import numpy as np

ROOT = Path(__file__).resolve().parents[2]

MODEL_PATH = ROOT / "outputs/models/xgboost_model.joblib"
DATA_PATH = ROOT / "outputs/models/model_dataset_enriched.csv"
POINT_PATH = ROOT / "outputs/gis/value_points_matched.gpkg"
PARCEL_PATH = ROOT / "outputs/gis/parcel_boundaries.gpkg"

OUT_DIR = ROOT / "outputs/gis"
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_GPKG = OUT_DIR / "parcel_prediction_map.gpkg"
OUT_CSV = OUT_DIR / "parcel_prediction_results.csv"
OUT_REPORT = OUT_DIR / "parcel_prediction_summary.json"

print("Loading model and data...")

model = joblib.load(MODEL_PATH)
data = pd.read_csv(DATA_PATH)
points = gpd.read_file(POINT_PATH)
parcels = gpd.read_file(PARCEL_PATH)

features = list(model.feature_names_in_)

# Ensure listing ID is unique
assert data["listing_id"].is_unique
assert points["listing_id"].is_unique

# Keep only geometrically matched points
matched = points[
    points["match_type"].astype(str).str.lower() == "within"
].copy()

# Preserve parcel index during model-data join
candidates = matched.drop(columns="geometry").merge(
    data,
    on="listing_id",
    how="inner",
    suffixes=("_point", ""),
    validate="one_to_one"
)

# Restore spatial parcel index
candidates = candidates.merge(
    matched[["listing_id", "index_right"]],
    on="listing_id",
    how="left",
    validate="one_to_one"
)

# Confirm expected model features exist
missing_features = [f for f in features if f not in candidates.columns]
if missing_features:
    raise ValueError(f"Missing model features: {missing_features}")

X = candidates[features].copy()

# Predict only with the trained pipeline
predicted = np.expm1(model.predict(X))
predicted = np.maximum(predicted, 0)

candidates["predicted_unit_tl_m2"] = predicted
candidates["prediction_status"] = "MODEL_PREDICTION"
candidates["prediction_model"] = "Baseline XGBoost"

# Link predictions to parcel geometry using listing ID -> parcel attributes.
# The spatial join's index_right identifies the matched parcel row.
parcel_lookup = matched[["listing_id", "index_right"]].copy()
parcel_lookup["index_right"] = parcel_lookup["index_right"].astype(int)

results = candidates.merge(
    parcel_lookup,
    on="listing_id",
    how="inner",
    validate="one_to_one"
)

# Attach parcel geometries
parcel_geometry = parcels.reset_index().rename(
    columns={"index": "parcel_index"}
)

results = results.merge(
    parcel_geometry[["parcel_index", "geometry"]],
    left_on="index_right",
    right_on="parcel_index",
    how="inner",
    validate="many_to_one"
)

predicted_gdf = gpd.GeoDataFrame(
    results,
    geometry="geometry",
    crs=parcels.crs
)

# Export predictions
predicted_gdf.to_file(
    OUT_GPKG,
    layer="parcel_predictions",
    driver="GPKG"
)

predicted_gdf.drop(columns="geometry").to_csv(
    OUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

summary = {
    "model": "Baseline XGBoost",
    "model_path": str(MODEL_PATH),
    "prediction_unit": "TL/m2",
    "total_parcels": int(len(parcels)),
    "matched_listings": int(len(matched)),
    "predicted_parcels": int(len(predicted_gdf)),
    "unpredicted_parcels": int(len(parcels) - len(predicted_gdf)),
    "prediction_min": float(predicted.min()),
    "prediction_median": float(np.median(predicted)),
    "prediction_mean": float(np.mean(predicted)),
    "prediction_max": float(predicted.max()),
    "crs": str(parcels.crs),
    "warning": (
        "Predictions are model estimates for parcels matched to listings. "
        "They are not official appraisals or a complete wall-to-wall "
        "prediction surface."
    )
}

OUT_REPORT.write_text(
    json.dumps(summary, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print("\n========== PREDICTION COMPLETE ==========")
print(json.dumps(summary, ensure_ascii=False, indent=2))
print("\nSaved:")
print(OUT_GPKG)
print(OUT_CSV)
print(OUT_REPORT)
