
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.metrics import (
    r2_score,
    mean_squared_error,
    mean_absolute_error
)

# =====================================================
# CONFIGURATION
# =====================================================

ROOT = Path(__file__).resolve().parents[2]

MODEL_DIR = ROOT / "outputs" / "models"
ENV_DIR = MODEL_DIR / "environmental"

BASELINE_PREDICTIONS = MODEL_DIR / "xgboost_predictions.csv"
ENV_PREDICTIONS = ENV_DIR / "environmental_model_predictions.csv"
DATASET = MODEL_DIR / "model_dataset_enriched.csv"

OUTPUT_DIR = ENV_DIR / "comparison"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# =====================================================
# 1. LOAD FILES
# =====================================================

print("[1/7] Loading prediction files...")

baseline = pd.read_csv(
    BASELINE_PREDICTIONS,
    dtype={"listing_no": str}
)

environmental = pd.read_csv(
    ENV_PREDICTIONS,
    dtype={"listing_id": str}
)

dataset = pd.read_csv(
    DATASET,
    dtype={
        "listing_id": str,
        "listing_no": str
    }
)

print("Baseline prediction rows:", len(baseline))
print("Environmental prediction rows:", len(environmental))
print("Dataset rows:", len(dataset))


# =====================================================
# 2. FILTER XGBOOST PREDICTIONS
# =====================================================

print("\n[2/7] Filtering XGBoost predictions...")

baseline = baseline.copy()

environmental = environmental[
    environmental["model"].astype(str).str.lower() == "xgboost"
].copy()

if baseline.empty or environmental.empty:
    raise ValueError("XGBoost predictions could not be found.")

baseline = baseline.rename(columns={
    "actual_unit_tl_m2": "baseline_actual",
    "predicted_unit_tl_m2": "baseline_predicted"
})

environmental = environmental.rename(columns={
    "actual_tl_m2": "environmental_actual",
    "predicted_tl_m2": "environmental_predicted"
})

print("Baseline XGBoost:", len(baseline))
print("Environmental XGBoost:", len(environmental))


# =====================================================
# 3. CREATE SAFE ID MAPPING
# =====================================================

print("\n[3/7] Creating listing ID mapping...")

mapping = dataset[
    ["listing_id", "listing_no"]
].drop_duplicates()

# A listing_no must point to exactly one listing_id.
mapping_counts = (
    mapping.groupby("listing_no")["listing_id"]
    .nunique()
)

ambiguous_listing_numbers = set(
    mapping_counts[mapping_counts > 1].index
)

print(
    "Ambiguous listing numbers:",
    len(ambiguous_listing_numbers)
)

safe_mapping = mapping[
    ~mapping["listing_no"].isin(ambiguous_listing_numbers)
].copy()

# Baseline predictions use listing_no.
baseline = baseline.merge(
    safe_mapping,
    on="listing_no",
    how="left",
    validate="many_to_one"
)

baseline = baseline.dropna(subset=["listing_id"])

baseline["listing_id"] = baseline["listing_id"].astype(str)

# Environmental predictions already use listing_id.
environmental["listing_id"] = (
    environmental["listing_id"].astype(str)
)

print("Baseline rows with safe IDs:", len(baseline))


# =====================================================
# 4. CHECK DUPLICATES
# =====================================================

print("\n[4/7] Checking duplicate prediction IDs...")

if baseline["listing_id"].duplicated().any():
    raise ValueError(
        "Duplicate listing IDs in baseline predictions."
    )

if environmental["listing_id"].duplicated().any():
    raise ValueError(
        "Duplicate listing IDs in environmental predictions."
    )


# =====================================================
# 5. MATCH TEST RECORDS
# =====================================================

print("\n[5/7] Matching test records...")

comparison = baseline[
    ["listing_id", "baseline_actual", "baseline_predicted"]
].merge(
    environmental[
        [
            "listing_id",
            "environmental_actual",
            "environmental_predicted"
        ]
    ],
    on="listing_id",
    how="inner",
    validate="one_to_one"
)

baseline_ids = set(baseline["listing_id"])
environmental_ids = set(environmental["listing_id"])
matched_ids = set(comparison["listing_id"])

print("Baseline unique test IDs:", len(baseline_ids))
print("Environmental unique test IDs:", len(environmental_ids))
print("Matched test IDs:", len(matched_ids))

baseline_only = sorted(baseline_ids - environmental_ids)
environmental_only = sorted(environmental_ids - baseline_ids)

print("Baseline-only IDs:", baseline_only)
print("Environmental-only IDs:", environmental_only)

# Both models must use exactly the same test records.
if baseline_ids != environmental_ids:
    raise ValueError(
        "TEST SETS DO NOT MATCH. "
        "Do not interpret this as a fair model comparison. "
        "See the printed unmatched IDs."
    )

if len(comparison) != len(baseline_ids):
    raise ValueError("Unexpected number of matched records.")

# Actual target values must agree.
actual_difference = np.abs(
    comparison["baseline_actual"]
    - comparison["environmental_actual"]
)

if (actual_difference > 0.01).any():
    raise ValueError(
        "Actual target values differ between prediction files."
    )

comparison["actual_tl_m2"] = (
    comparison["baseline_actual"]
)

comparison["baseline_error"] = (
    comparison["actual_tl_m2"]
    - comparison["baseline_predicted"]
)

comparison["environmental_error"] = (
    comparison["actual_tl_m2"]
    - comparison["environmental_predicted"]
)

comparison["baseline_absolute_error"] = (
    comparison["baseline_error"].abs()
)

comparison["environmental_absolute_error"] = (
    comparison["environmental_error"].abs()
)

comparison["absolute_error_difference"] = (
    comparison["environmental_absolute_error"]
    - comparison["baseline_absolute_error"]
)

comparison["squared_error_difference"] = (
    comparison["environmental_error"] ** 2
    - comparison["baseline_error"] ** 2
)


# =====================================================
# 6. CALCULATE METRICS
# =====================================================

print("\n[6/7] Calculating comparison metrics...")

y_true = comparison["actual_tl_m2"]

baseline_pred = comparison["baseline_predicted"]
environmental_pred = comparison["environmental_predicted"]


def calculate_metrics(name, actual, predicted):

    return {
        "model": name,
        "R2": r2_score(actual, predicted),
        "RMSE_TL_m2": np.sqrt(
            mean_squared_error(actual, predicted)
        ),
        "MAE_TL_m2": mean_absolute_error(
            actual, predicted
        )
    }


results = pd.DataFrame([
    calculate_metrics(
        "Baseline XGBoost",
        y_true,
        baseline_pred
    ),
    calculate_metrics(
        "Environmental XGBoost",
        y_true,
        environmental_pred
    )
])

baseline_rmse = results.loc[
    results["model"] == "Baseline XGBoost",
    "RMSE_TL_m2"
].iloc[0]

environmental_rmse = results.loc[
    results["model"] == "Environmental XGBoost",
    "RMSE_TL_m2"
].iloc[0]

baseline_mae = results.loc[
    results["model"] == "Baseline XGBoost",
    "MAE_TL_m2"
].iloc[0]

environmental_mae = results.loc[
    results["model"] == "Environmental XGBoost",
    "MAE_TL_m2"
].iloc[0]

rmse_change_pct = (
    (environmental_rmse - baseline_rmse)
    / baseline_rmse * 100
)

mae_change_pct = (
    (environmental_mae - baseline_mae)
    / baseline_mae * 100
)

print("\nMODEL PERFORMANCE:")
print(results.to_string(index=False))

print("\nERROR CHANGE:")
print(f"RMSE change: {rmse_change_pct:+.2f}%")
print(f"MAE change: {mae_change_pct:+.2f}%")

if rmse_change_pct < 0:
    print("RMSE: Environmental model improved.")
elif rmse_change_pct > 0:
    print("RMSE: Environmental model became worse.")
else:
    print("RMSE: No change.")

if mae_change_pct < 0:
    print("MAE: Environmental model improved.")
elif mae_change_pct > 0:
    print("MAE: Environmental model became worse.")
else:
    print("MAE: No change.")


# =====================================================
# 7. SAVE OUTPUTS
# =====================================================

print("\n[7/7] Saving comparison outputs...")

results.to_csv(
    OUTPUT_DIR / "matched_model_comparison.csv",
    index=False,
    encoding="utf-8-sig"
)

comparison.to_csv(
    OUTPUT_DIR / "matched_predictions.csv",
    index=False,
    encoding="utf-8-sig"
)

summary = f"""
BASELINE VS ENVIRONMENTAL XGBOOST
================================

Matched test records: {len(comparison)}

Test ID sets: IDENTICAL
Actual target values: VERIFIED

BASELINE XGBOOST
R2: {results.iloc[0]['R2']:.6f}
RMSE: {baseline_rmse:.4f} TL/m2
MAE: {baseline_mae:.4f} TL/m2

ENVIRONMENTAL XGBOOST
R2: {results.iloc[1]['R2']:.6f}
RMSE: {environmental_rmse:.4f} TL/m2
MAE: {environmental_mae:.4f} TL/m2

ERROR CHANGE
RMSE: {rmse_change_pct:+.2f}%
MAE: {mae_change_pct:+.2f}%

Negative error change means improvement.
Positive error change means deterioration.

This comparison is valid only for the matched test records.
It does not establish causal effects of environmental variables.
"""

with open(
    OUTPUT_DIR / "comparison_summary.txt",
    "w",
    encoding="utf-8"
) as f:
    f.write(summary)

print("\n" + "=" * 65)
print("MATCHED MODEL COMPARISON COMPLETED")
print("=" * 65)
print("Output directory:", OUTPUT_DIR)
print("Original datasets and models were not modified.")
