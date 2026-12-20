
from pathlib import Path
import json
import warnings

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.impute import SimpleImputer

from sklearn.model_selection import (
    GroupShuffleSplit,
    GroupKFold,
    RandomizedSearchCV
)

from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import (
    r2_score,
    mean_squared_error,
    mean_absolute_error
)

from xgboost import XGBRegressor
from lightgbm import LGBMRegressor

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

OUTPUT_DIR = ROOT / "outputs" / "models" / "environmental"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET = "unit_tl_m2"

BLOCK_SIZE_METERS = 1000
RANDOM_STATE = 42
TEST_SIZE = 0.20
N_SPLITS = 4
N_ITER = 8


# ==================================================
# 2. FEATURE DEFINITIONS
# ==================================================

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


# ==================================================
# 3. LOAD DATA
# ==================================================

print("[1/8] Loading datasets...")

df = pd.read_csv(DATA_PATH, dtype={"listing_id": str})
old_df = pd.read_csv(OLD_DATA_PATH, dtype={"listing_id": str})

print(f"Environmental dataset: {len(df)}")
print(f"Original dataset: {len(old_df)}")

if TARGET not in df.columns:
    raise ValueError(f"Target column missing: {TARGET}")

if "listing_id" not in df.columns:
    raise ValueError("listing_id missing.")

if df["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing IDs detected.")

if old_df["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing IDs in original dataset.")

# Preserve a common row order for both datasets.
df = df.sort_values("listing_id").reset_index(drop=True)
old_df = old_df.sort_values("listing_id").reset_index(drop=True)

if not df["listing_id"].equals(old_df["listing_id"]):
    raise ValueError(
        "Original and environmental datasets do not contain "
        "the same listing IDs in the same order."
    )

# Use only valid positive target records.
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

if len(df) != len(old_df):
    raise ValueError("Valid record counts differ.")

print(f"Valid records: {len(df)}")


# ==================================================
# 4. SPATIAL BLOCKS
# ==================================================

print("\n[2/8] Creating spatial blocks...")

required_coordinates = ["projected_x", "projected_y"]

for column in required_coordinates:
    if column not in df.columns:
        raise ValueError(
            f"Required spatial coordinate missing: {column}"
        )

if not np.allclose(
    df["projected_x"].to_numpy(),
    old_df["projected_x"].to_numpy(),
    equal_nan=True
):
    raise ValueError("projected_x differs between datasets.")

if not np.allclose(
    df["projected_y"].to_numpy(),
    old_df["projected_y"].to_numpy(),
    equal_nan=True
):
    raise ValueError("projected_y differs between datasets.")

groups = (
    np.floor(df["projected_x"] / BLOCK_SIZE_METERS)
    .astype(int)
    .astype(str)
    + "_"
    + np.floor(df["projected_y"] / BLOCK_SIZE_METERS)
    .astype(int)
    .astype(str)
)

print(f"Spatial blocks: {groups.nunique()}")


# ==================================================
# 5. TRAIN / TEST SPLIT
# ==================================================

print("\n[3/8] Creating spatial train/test split...")

splitter = GroupShuffleSplit(
    n_splits=30,
    test_size=TEST_SIZE,
    random_state=RANDOM_STATE
)

train_idx, test_idx = next(
    splitter.split(df, df[TARGET], groups)
)

X_train_df = df.iloc[train_idx].copy()
X_test_df = df.iloc[test_idx].copy()

y_train = np.log1p(
    X_train_df[TARGET].to_numpy()
)

y_test = X_test_df[TARGET].to_numpy()

train_groups = groups.iloc[train_idx].to_numpy()
test_groups = groups.iloc[test_idx].to_numpy()

print(f"Training records: {len(train_idx)}")
print(f"Testing records: {len(test_idx)}")
print(f"Training blocks: {len(np.unique(train_groups))}")
print(f"Testing blocks: {len(np.unique(test_groups))}")

if set(train_groups) & set(test_groups):
    raise RuntimeError("Spatial block leakage detected.")

# Save exact split IDs for reproducibility.
split_report = {
    "random_state": RANDOM_STATE,
    "block_size_meters": BLOCK_SIZE_METERS,
    "test_size": TEST_SIZE,
    "train_listing_ids": (
        X_train_df["listing_id"].tolist()
    ),
    "test_listing_ids": (
        X_test_df["listing_id"].tolist()
    ),
    "training_records": len(train_idx),
    "testing_records": len(test_idx),
}

with open(
    OUTPUT_DIR / "environmental_split.json",
    "w",
    encoding="utf-8"
) as f:
    json.dump(
        split_report,
        f,
        indent=4,
        ensure_ascii=False
    )


# ==================================================
# 6. FEATURE SELECTION
# ==================================================

print("\n[4/8] Preparing feature columns...")

environmental_columns = [
    column
    for column in df.columns
    if column not in old_df.columns
]

# All environmental features should be numeric.
for column in environmental_columns:
    df[column] = pd.to_numeric(
        df[column],
        errors="coerce"
    )

numeric_features = [
    column
    for column in NUMERIC_BASE
    if column in df.columns
]

categorical_features = [
    column
    for column in CATEGORICAL_BASE
    if column in df.columns
]

numeric_features += environmental_columns

# Avoid accidental duplicate feature names.
numeric_features = list(dict.fromkeys(numeric_features))
categorical_features = list(dict.fromkeys(categorical_features))

excluded_columns = {
    TARGET,
    "listing_id",
    "projected_x",
    "projected_y",
}

numeric_features = [
    column
    for column in numeric_features
    if column not in excluded_columns
]

categorical_features = [
    column
    for column in categorical_features
    if column not in excluded_columns
]

if not environmental_columns:
    raise ValueError("No environmental features detected.")

if len(environmental_columns) != 37:
    raise ValueError(
        f"Expected 37 environmental features, "
        f"found {len(environmental_columns)}."
    )

print(f"Base numeric features: {len(numeric_features) - 37}")
print(f"Environmental features: {len(environmental_columns)}")
print(f"Categorical features: {len(categorical_features)}")

feature_columns = numeric_features + categorical_features

X_train = X_train_df[feature_columns].copy()
X_test = X_test_df[feature_columns].copy()

# Convert categorical values to regular Python objects.
# Replace pandas.NA with numpy.nan for sklearn compatibility.
for column in categorical_features:
    X_train[column] = (
        X_train[column]
        .astype(object)
        .where(X_train[column].notna(), np.nan)
    )

    X_test[column] = (
        X_test[column]
        .astype(object)
        .where(X_test[column].notna(), np.nan)
    )


# ==================================================
# 7. PREPROCESSING
# ==================================================

numeric_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler())
])

categorical_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("encoder", OneHotEncoder(handle_unknown="ignore"))
])

preprocessor = ColumnTransformer([
    ("numeric", numeric_pipeline, numeric_features),
    ("categorical", categorical_pipeline, categorical_features)
])


# ==================================================
# 8. SPATIAL CROSS VALIDATION
# ==================================================

print("\n[5/8] Preparing spatial cross-validation...")

number_of_train_blocks = len(np.unique(train_groups))

cv_splits = min(N_SPLITS, number_of_train_blocks)

if cv_splits < 2:
    raise ValueError("Not enough training blocks for GroupKFold.")

cv = GroupKFold(n_splits=cv_splits)

print(f"GroupKFold splits: {cv_splits}")


# ==================================================
# 9. MODELS AND SEARCH SPACES
# ==================================================

models = {
    "RandomForest": (
        RandomForestRegressor(
            random_state=RANDOM_STATE,
            n_jobs=1
        ),
        {
            "model__n_estimators": [100, 150, 200, 300],
            "model__max_depth": [None, 5, 10, 15, 20],
            "model__min_samples_split": [2, 5, 10],
            "model__min_samples_leaf": [1, 2, 4],
            "model__max_features": ["sqrt", 0.7, 1.0],
        }
    ),

    "XGBoost": (
        XGBRegressor(
            objective="reg:squarederror",
            random_state=RANDOM_STATE,
            n_jobs=1,
            verbosity=0
        ),
        {
            "model__n_estimators": [100, 150, 200, 300],
            "model__max_depth": [2, 3, 4, 5],
            "model__learning_rate": [0.01, 0.03, 0.05, 0.1],
            "model__subsample": [0.7, 0.8, 1.0],
            "model__colsample_bytree": [0.7, 0.8, 1.0],
        }
    ),

    "LightGBM": (
        LGBMRegressor(
            random_state=RANDOM_STATE,
            n_jobs=1,
            verbosity=-1
        ),
        {
            "model__n_estimators": [100, 150, 200, 300],
            "model__max_depth": [-1, 3, 5, 7],
            "model__learning_rate": [0.01, 0.03, 0.05, 0.1],
            "model__num_leaves": [7, 15, 20, 31],
            "model__min_child_samples": [5, 10, 15, 20],
        }
    )
}


# ==================================================
# 10. MODEL TRAINING
# ==================================================

print("\n[6/8] Training environmental models...")

results = []
prediction_frames = []
best_models = {}

for model_name, (estimator, parameters) in models.items():

    print("\n" + "=" * 55)
    print(f"TRAINING: {model_name}")
    print("=" * 55)

    pipeline = Pipeline([
        ("preprocessor", preprocessor),
        ("model", estimator)
    ])

    search = RandomizedSearchCV(
        estimator=pipeline,
        param_distributions=parameters,
        n_iter=N_ITER,
        scoring="neg_root_mean_squared_error",
        cv=cv,
        random_state=RANDOM_STATE,
        n_jobs=1,
        verbose=1,
        refit=True
    )

    search.fit(
        X_train,
        y_train,
        groups=train_groups
    )

    best_model = search.best_estimator_

    predictions_log = best_model.predict(X_test)

    predictions = np.maximum(
        0,
        np.expm1(predictions_log)
    )

    r2 = r2_score(y_test, predictions)

    rmse = np.sqrt(
        mean_squared_error(y_test, predictions)
    )

    mae = mean_absolute_error(y_test, predictions)

    print(f"Best CV RMSE (log): {-search.best_score_:.6f}")
    print(f"Test R2: {r2:.6f}")
    print(f"Test RMSE: {rmse:.2f} TL/m²")
    print(f"Test MAE: {mae:.2f} TL/m²")

    results.append({
        "model": model_name,
        "cv_rmse_log": -search.best_score_,
        "r2": r2,
        "rmse_tl_m2": rmse,
        "mae_tl_m2": mae,
        "best_params": json.dumps(
            search.best_params_,
            ensure_ascii=False
        )
    })

    prediction_frames.append(
        pd.DataFrame({
            "listing_id": X_test_df["listing_id"].values,
            "model": model_name,
            "actual_tl_m2": y_test,
            "predicted_tl_m2": predictions,
            "residual_tl_m2": y_test - predictions
        })
    )

    best_models[model_name] = best_model

    joblib.dump(
        best_model,
        OUTPUT_DIR / f"{model_name.lower()}_environmental.joblib"
    )


# ==================================================
# 11. SAVE RESULTS
# ==================================================

print("\n[7/8] Saving model results...")

comparison = pd.DataFrame(results).sort_values(
    "rmse_tl_m2"
)

predictions_df = pd.concat(
    prediction_frames,
    ignore_index=True
)

comparison.to_csv(
    OUTPUT_DIR / "environmental_model_comparison.csv",
    index=False,
    encoding="utf-8-sig"
)

predictions_df.to_csv(
    OUTPUT_DIR / "environmental_model_predictions.csv",
    index=False,
    encoding="utf-8-sig"
)

with open(
    OUTPUT_DIR / "environmental_training_summary.json",
    "w",
    encoding="utf-8"
) as f:
    json.dump(
        {
            "records": len(df),
            "training_records": len(train_idx),
            "testing_records": len(test_idx),
            "spatial_blocks": int(groups.nunique()),
            "block_size_meters": BLOCK_SIZE_METERS,
            "random_state": RANDOM_STATE,
            "target": TARGET,
            "target_transform": "log1p",
            "environmental_feature_count": len(environmental_columns),
            "numeric_feature_count": len(numeric_features),
            "categorical_feature_count": len(categorical_features),
            "results": results
        },
        f,
        indent=4,
        ensure_ascii=False
    )


# ==================================================
# 12. FINAL COMPARISON
# ==================================================

print("\n[8/8] Final comparison...")

print("\n")

print(
    comparison[
        ["model", "r2", "rmse_tl_m2", "mae_tl_m2"]
    ].to_string(index=False)
)

print("\n" + "=" * 55)
print("ENVIRONMENTAL MODEL TRAINING COMPLETE")
print("=" * 55)

print(f"Output directory: {OUTPUT_DIR}")
print("Original models and datasets were not overwritten.")
