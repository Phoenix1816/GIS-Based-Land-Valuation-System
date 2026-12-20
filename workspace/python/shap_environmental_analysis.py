
from pathlib import Path
import warnings

import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import shap

from sklearn.model_selection import GroupShuffleSplit

warnings.filterwarnings("ignore")


# ==================================================
# 1. CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

DATA_PATH = (
    ROOT / "outputs" / "models"
    / "model_dataset_with_environmental_features.csv"
)

OLD_DATA_PATH = (
    ROOT / "outputs" / "models"
    / "model_dataset_enriched.csv"
)

MODEL_PATH = (
    ROOT / "outputs" / "models"
    / "environmental"
    / "xgboost_environmental.joblib"
)

OUTPUT_DIR = (
    ROOT / "outputs" / "models"
    / "environmental" / "shap"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET = "unit_tl_m2"

BLOCK_SIZE_METERS = 1000
RANDOM_STATE = 42
TEST_SIZE = 0.20

# Number of environmental dependence plots
TOP_ENVIRONMENTAL_FEATURES = 8


# ==================================================
# 2. LOAD DATA AND MODEL
# ==================================================

print("[1/7] Loading datasets and model...")

df = pd.read_csv(DATA_PATH, dtype={"listing_id": str})
old_df = pd.read_csv(OLD_DATA_PATH, dtype={"listing_id": str})

model_pipeline = joblib.load(MODEL_PATH)

print(f"Environmental records: {len(df)}")
print(f"Original records: {len(old_df)}")

if not df["listing_id"].equals(
    old_df.sort_values("listing_id")["listing_id"].reset_index(drop=True)
):
    # Sort both datasets before checking their IDs.
    df = df.sort_values("listing_id").reset_index(drop=True)
    old_df = old_df.sort_values("listing_id").reset_index(drop=True)

if df["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing IDs detected.")

df = df.sort_values("listing_id").reset_index(drop=True)
old_df = old_df.sort_values("listing_id").reset_index(drop=True)

if not df["listing_id"].equals(old_df["listing_id"]):
    raise ValueError("Dataset listing IDs do not match.")

df[TARGET] = pd.to_numeric(df[TARGET], errors="coerce")
old_df[TARGET] = pd.to_numeric(old_df[TARGET], errors="coerce")

valid_mask = (
    df[TARGET].notna()
    & (df[TARGET] > 0)
    & old_df[TARGET].notna()
    & (old_df[TARGET] > 0)
)

df = df.loc[valid_mask].reset_index(drop=True)
old_df = old_df.loc[valid_mask].reset_index(drop=True)

print(f"Valid records: {len(df)}")


# ==================================================
# 3. RECREATE THE ORIGINAL TEST SPLIT
# ==================================================

print("\n[2/7] Recreating spatial test split...")

if not {"projected_x", "projected_y"}.issubset(df.columns):
    raise ValueError("Projected coordinates are missing.")

groups = (
    np.floor(df["projected_x"] / BLOCK_SIZE_METERS)
    .astype(int)
    .astype(str)
    + "_"
    + np.floor(df["projected_y"] / BLOCK_SIZE_METERS)
    .astype(int)
    .astype(str)
)

splitter = GroupShuffleSplit(
    n_splits=30,
    test_size=TEST_SIZE,
    random_state=RANDOM_STATE
)

train_idx, test_idx = next(
    splitter.split(df, df[TARGET], groups)
)

X_test_df = df.iloc[test_idx].copy()

print(f"Test records: {len(X_test_df)}")
print(f"Test spatial blocks: {groups.iloc[test_idx].nunique()}")

# Check against the saved split IDs.
split_path = (
    ROOT / "outputs" / "models"
    / "environmental" / "environmental_split.json"
)

if split_path.exists():
    import json

    with open(split_path, "r", encoding="utf-8") as f:
        saved_split = json.load(f)

    saved_test_ids = set(saved_split["test_listing_ids"])
    recreated_test_ids = set(X_test_df["listing_id"])

    if saved_test_ids != recreated_test_ids:
        raise ValueError(
            "Recreated test IDs do not match environmental_split.json."
        )

    print("Saved test split verified.")


# ==================================================
# 4. PREPARE MODEL FEATURES
# ==================================================

print("\n[3/7] Preparing model features...")

NUMERIC_BASE = [
    "area_m2",
    "latitude",
    "longitude",
    "parcel_alan_m2",
    "parcel_area_m2_calc",
    "parcel_declared_area_difference_pct",
    "parcel_geometry_area_difference_pct",
]

CATEGORICAL_BASE = [
    "zoning_status",
    "property_type",
    "title_deed",
    "neighborhood",
    "parcel_nitelik",
    "match_type",
    "has_parcel_match",
    "has_cadastral_record",
]

environmental_columns = [
    column
    for column in df.columns
    if column not in old_df.columns
]

for column in environmental_columns:
    df[column] = pd.to_numeric(
        df[column],
        errors="coerce"
    )

numeric_features = [
    column for column in NUMERIC_BASE
    if column in df.columns
]

categorical_features = [
    column for column in CATEGORICAL_BASE
    if column in df.columns
]

numeric_features += environmental_columns

numeric_features = list(dict.fromkeys(numeric_features))
categorical_features = list(dict.fromkeys(categorical_features))

excluded_columns = {
    TARGET,
    "listing_id",
    "projected_x",
    "projected_y",
}

numeric_features = [
    c for c in numeric_features
    if c not in excluded_columns
]

categorical_features = [
    c for c in categorical_features
    if c not in excluded_columns
]

feature_columns = numeric_features + categorical_features

X_test = X_test_df[feature_columns].copy()

for column in environmental_columns:
    X_test[column] = pd.to_numeric(
        X_test[column],
        errors="coerce"
    )

for column in categorical_features:
    X_test[column] = (
        X_test[column]
        .astype(object)
        .where(X_test[column].notna(), np.nan)
    )

print(f"Numeric features: {len(numeric_features)}")
print(f"Categorical features: {len(categorical_features)}")
print(f"Environmental features: {len(environmental_columns)}")


# ==================================================
# 5. TRANSFORM DATA AND CALCULATE SHAP
# ==================================================

print("\n[4/7] Transforming test data...")

preprocessor = model_pipeline.named_steps["preprocessor"]
xgb_model = model_pipeline.named_steps["model"]

X_test_transformed = preprocessor.transform(X_test)

if hasattr(X_test_transformed, "toarray"):
    X_test_transformed = X_test_transformed.toarray()

X_test_transformed = np.asarray(
    X_test_transformed,
    dtype=np.float64
)

feature_names = preprocessor.get_feature_names_out()

if X_test_transformed.shape[1] != len(feature_names):
    raise ValueError("Transformed feature names and data dimensions differ.")

print(f"Transformed test shape: {X_test_transformed.shape}")

print("\n[5/7] Calculating SHAP values...")

explainer = shap.TreeExplainer(xgb_model)

shap_values = explainer.shap_values(
    X_test_transformed
)

shap_values = np.asarray(shap_values)

if shap_values.ndim == 3:
    shap_values = shap_values[:, :, 0]

if shap_values.shape != X_test_transformed.shape:
    raise ValueError(
        f"Unexpected SHAP shape: {shap_values.shape}"
    )

expected_value = float(
    np.asarray(explainer.expected_value).reshape(-1)[0]
)

print(f"SHAP values shape: {shap_values.shape}")
print(f"Expected value: {expected_value:.6f}")


# ==================================================
# 6. FEATURE IMPORTANCE
# ==================================================

print("\n[6/7] Creating feature importance report...")

importance = pd.DataFrame({
    "feature": feature_names,
    "mean_abs_shap": np.abs(shap_values).mean(axis=0),
    "mean_shap": shap_values.mean(axis=0),
})

importance = importance.sort_values(
    "mean_abs_shap",
    ascending=False
).reset_index(drop=True)

importance["rank"] = np.arange(1, len(importance) + 1)

importance.to_csv(
    OUTPUT_DIR / "shap_feature_importance.csv",
    index=False,
    encoding="utf-8-sig"
)

# Identify environmental variables in transformed feature names.
environmental_importance = importance[
    importance["feature"].apply(
        lambda name: any(
            str(name).endswith("__" + env)
            or str(name) == env
            for env in environmental_columns
        )
    )
].copy()

environmental_importance.to_csv(
    OUTPUT_DIR / "shap_environmental_importance.csv",
    index=False,
    encoding="utf-8-sig"
)

print("\nTOP 15 FEATURES:")
print(importance.head(15).to_string(index=False))

print("\nTOP ENVIRONMENTAL FEATURES:")
print(environmental_importance.head(15).to_string(index=False))


# ==================================================
# 7. VISUALIZATIONS
# ==================================================

print("\n[7/7] Creating SHAP visualizations...")

# Summary plot
shap.summary_plot(
    shap_values,
    X_test_transformed,
    feature_names=feature_names,
    show=False,
    max_display=20
)

plt.title(
    "SHAP Summary - Environmental XGBoost",
    fontsize=13
)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "shap_summary.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close()


# Bar plot
shap.summary_plot(
    shap_values,
    X_test_transformed,
    feature_names=feature_names,
    plot_type="bar",
    show=False,
    max_display=20
)

plt.title(
    "Mean Absolute SHAP Importance",
    fontsize=13
)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "shap_bar.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close()


# Dependence plots for top environmental variables.
top_environmental = environmental_importance.head(
    TOP_ENVIRONMENTAL_FEATURES
)

for _, row in top_environmental.iterrows():

    feature_name = row["feature"]

    feature_index = list(feature_names).index(feature_name)

    feature_values = X_test_transformed[:, feature_index]
    feature_shap = shap_values[:, feature_index]

    plt.figure(figsize=(8, 5))

    plt.scatter(
        feature_values,
        feature_shap,
        alpha=0.75
    )

    plt.axhline(
        0,
        linestyle="--",
        linewidth=1
    )

    plt.xlabel(feature_name)
    plt.ylabel("SHAP value (log price scale)")
    plt.title(
        f"SHAP Dependence: {feature_name}",
        fontsize=11
    )

    plt.tight_layout()

    safe_name = (
        feature_name
        .replace("/", "_")
        .replace(" ", "_")
        .replace(":", "_")
        .replace("\\", "_")
    )

    plt.savefig(
        OUTPUT_DIR / f"dependence_{safe_name}.png",
        dpi=250,
        bbox_inches="tight"
    )

    plt.close()


# Save test listing predictions for reference.
predictions_log = model_pipeline.predict(X_test)

predictions = np.maximum(
    0,
    np.expm1(predictions_log)
)

test_results = pd.DataFrame({
    "listing_id": X_test_df["listing_id"].values,
    "actual_tl_m2": X_test_df[TARGET].values,
    "predicted_tl_m2": predictions,
    "residual_tl_m2": (
        X_test_df[TARGET].values - predictions
    )
})

test_results.to_csv(
    OUTPUT_DIR / "shap_test_predictions.csv",
    index=False,
    encoding="utf-8-sig"
)


# Save analysis metadata.
summary = [
    "ENVIRONMENTAL XGBOOST - SHAP ANALYSIS",
    "=" * 50,
    f"Test records: {len(X_test_df)}",
    f"Environmental features: {len(environmental_columns)}",
    f"Transformed model features: {len(feature_names)}",
    f"Expected SHAP value: {expected_value:.8f}",
    "",
    "SHAP values represent contributions on the log1p target scale.",
    "They describe model behavior, not causal effects.",
    "The test set is small; interpret rankings as exploratory.",
    "",
    "TOP 15 FEATURES:",
    importance.head(15).to_string(index=False),
    "",
    "TOP ENVIRONMENTAL FEATURES:",
    environmental_importance.head(15).to_string(index=False),
]

with open(
    OUTPUT_DIR / "shap_analysis_summary.txt",
    "w",
    encoding="utf-8"
) as f:
    f.write("\n".join(summary))


print("\n" + "=" * 55)
print("SHAP ANALYSIS COMPLETED")
print("=" * 55)

print(f"Output directory: {OUTPUT_DIR}")
print("Original datasets and trained models were not modified.")
