from pathlib import Path
import json
import warnings

import joblib
import numpy as np
import pandas as pd
import shap

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, RandomizedSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import RandomForestRegressor

from xgboost import XGBRegressor
from lightgbm import LGBMRegressor

warnings.filterwarnings("ignore")

# --------------------------------------------------
# PATHS AND CONFIGURATION
# --------------------------------------------------

# Project layout expected:
# GIS_PROJECT/
#   workspace/python/train_models_osm.py
#   outputs/models/model_dataset_enriched_osm.csv  (private input)
#
# The script resolves paths relative to itself; no machine-specific path is used.
BASE_DIR = Path(__file__).resolve().parents[2]
INPUT_FILE = BASE_DIR / "outputs" / "models" / "model_dataset_enriched_osm.csv"
OUTPUT_DIR = BASE_DIR / "outputs" / "models" / "osm_run"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
BLOCK_SIZE_METERS = 1000
TARGET = "unit_tl_m2"

# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

print("Veri yükleniyor...")

if not INPUT_FILE.is_file():
    raise FileNotFoundError(
        "Eğitim veri seti bulunamadı. Beklenen özel veri dosyası: "
        "outputs/models/model_dataset_enriched_osm.csv"
    )

df = pd.read_csv(INPUT_FILE)
print(f"Toplam kayıt: {len(df)}")

if TARGET not in df.columns:
    raise ValueError(f"Hedef sütun bulunamadı: {TARGET}")

df[TARGET] = pd.to_numeric(df[TARGET], errors="coerce")
df = df.dropna(subset=[TARGET])
df = df[df[TARGET] > 0].copy()

if df.empty:
    raise ValueError("Pozitif ve geçerli hedef değeri içeren kayıt bulunamadı.")

# --------------------------------------------------
# FEATURE SELECTION
# --------------------------------------------------

numeric_features = [
    "area_m2",
    "latitude",
    "longitude",
    "parcel_alan_m2",
    "parcel_area_m2_calc",
    "parcel_declared_area_difference_pct",
    "parcel_geometry_area_difference_pct",
    "dist_nearest_road_m",
    "dist_major_road_m",
    "dist_transit_m",
    "dist_school_m",
    "dist_hospital_m",
    "dist_park_m",
    "dist_water_m",
]

categorical_features = [
    "zoning_status",
    "property_type",
    "title_deed",
    "neighborhood",
    "parcel_nitelik",
    "match_type",
    "has_parcel_match",
    "has_cadastral_record",
]

numeric_features = [column for column in numeric_features if column in df.columns]
categorical_features = [column for column in categorical_features if column in df.columns]
feature_columns = numeric_features + categorical_features

if not feature_columns:
    raise ValueError("Kullanılabilir özellik bulunamadı. CSV sütunlarını kontrol edin.")

X = df[feature_columns].copy()
y = np.log1p(df[TARGET].to_numpy(dtype=float))

for column in categorical_features:
    X[column] = X[column].fillna("Bilinmiyor").astype(str)

for column in numeric_features:
    X[column] = pd.to_numeric(X[column], errors="coerce")

# --------------------------------------------------
# SPATIAL BLOCKS
# --------------------------------------------------

coordinate_columns = {"projected_x", "projected_y"}
if not coordinate_columns.issubset(df.columns):
    raise ValueError("Mekânsal blok CV için projected_x ve projected_y sütunları gerekli.")

x_coord = pd.to_numeric(df["projected_x"], errors="coerce")
y_coord = pd.to_numeric(df["projected_y"], errors="coerce")
valid_coords = x_coord.notna() & y_coord.notna()

if not valid_coords.all():
    raise ValueError("Bazı kayıtların projeksiyon koordinatları eksik.")

block_x = np.floor(x_coord / BLOCK_SIZE_METERS).astype(int)
block_y = np.floor(y_coord / BLOCK_SIZE_METERS).astype(int)
groups = (block_x.astype(str) + "_" + block_y.astype(str)).to_numpy()
unique_blocks = np.unique(groups)

print(f"Mekânsal blok sayısı: {len(unique_blocks)}")

if len(unique_blocks) < 3:
    raise ValueError(
        "Mekânsal blok sayısı 3'ten az. BLOCK_SIZE_METERS değerini "
        "uygun şekilde küçültüp tekrar deneyin."
    )

# İlan numarası yalnızca yerel veri kalite kontrolünde kullanılır.
# Bu alan hiçbir tahmin/sonuç dosyasına yazılmaz.
if "listing_no" in df.columns:
    duplicate_block_check = pd.DataFrame(
        {
            "listing_no": df["listing_no"].astype(str),
            "block": groups,
        }
    ).groupby("listing_no")["block"].nunique()
    cross_block_duplicates = int((duplicate_block_check > 1).sum())
    print(
        "Birden fazla mekânsal bloğa düşen tekrar ilan numarası sayısı: "
        f"{cross_block_duplicates} (yalnızca yerel kontrol)"
    )

# --------------------------------------------------
# SPATIAL TRAIN / TEST SPLIT
# --------------------------------------------------

splitter = GroupShuffleSplit(
    n_splits=30,
    test_size=0.20,
    random_state=RANDOM_STATE,
)
train_idx, test_idx = next(splitter.split(X, y, groups))

X_train = X.iloc[train_idx]
X_test = X.iloc[test_idx]
y_train = y[train_idx]
y_test = y[test_idx]
groups_train = groups[train_idx]

print(f"Eğitim kayıtları: {len(train_idx)}")
print(f"Test kayıtları: {len(test_idx)}")
print(f"Eğitim blokları: {len(np.unique(groups_train))}")

# --------------------------------------------------
# PREPROCESSING
# --------------------------------------------------

numeric_pipeline = Pipeline(
    [
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ]
)

categorical_pipeline = Pipeline(
    [
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore")),
    ]
)

transformers = []
if numeric_features:
    transformers.append(("numeric", numeric_pipeline, numeric_features))
if categorical_features:
    transformers.append(("categorical", categorical_pipeline, categorical_features))

preprocessor = ColumnTransformer(transformers=transformers)

# --------------------------------------------------
# MODELS AND SEARCH SPACES
# --------------------------------------------------

models = {
    "RandomForest": (
        RandomForestRegressor(random_state=RANDOM_STATE, n_jobs=-1),
        {
            "model__n_estimators": [200, 300, 500],
            "model__max_depth": [None, 5, 10, 15],
            "model__min_samples_split": [2, 4, 6],
            "model__min_samples_leaf": [1, 2, 3],
            "model__max_features": ["sqrt", 0.8, 1.0],
        },
    ),
    "XGBoost": (
        XGBRegressor(
            objective="reg:squarederror",
            eval_metric="rmse",
            tree_method="hist",
            random_state=RANDOM_STATE,
            n_jobs=-1,
            verbosity=0,
        ),
        {
            "model__n_estimators": [150, 250, 400],
            "model__max_depth": [2, 3, 4, 5],
            "model__learning_rate": [0.02, 0.05, 0.1],
            "model__subsample": [0.8, 1.0],
            "model__colsample_bytree": [0.8, 1.0],
        },
    ),
    "LightGBM": (
        LGBMRegressor(
            objective="regression",
            random_state=RANDOM_STATE,
            verbosity=-1,
            n_jobs=-1,
        ),
        {
            "model__n_estimators": [150, 250, 400],
            "model__max_depth": [-1, 3, 5, 7],
            "model__learning_rate": [0.02, 0.05, 0.1],
            "model__num_leaves": [7, 15, 31],
            "model__min_child_samples": [5, 10, 20],
        },
    ),
}

n_splits = min(4, len(np.unique(groups_train)))
if n_splits < 2:
    raise ValueError("Eğitim verisinde GroupKFold için yeterli mekânsal blok yok.")

cv = GroupKFold(n_splits=n_splits)

# --------------------------------------------------
# TRAINING
# --------------------------------------------------

results = []
trained_models = {}

for model_name, (model, param_grid) in models.items():
    print("\n" + "=" * 55)
    print(f"{model_name} eğitiliyor...")
    print("=" * 55)

    pipeline = Pipeline(
        [
            ("preprocessor", preprocessor),
            ("model", model),
        ]
    )

    search = RandomizedSearchCV(
        estimator=pipeline,
        param_distributions=param_grid,
        n_iter=8,
        scoring="neg_root_mean_squared_error",
        cv=cv,
        random_state=RANDOM_STATE,
        n_jobs=1,
        verbose=1,
        error_score="raise",
    )

    search.fit(X_train, y_train, groups=groups_train)
    best_model = search.best_estimator_

    # Log ölçeğinden TL/m² ölçeğine dönüştür.
    predictions_log = best_model.predict(X_test)
    predictions = np.maximum(0, np.expm1(predictions_log))
    actual = np.expm1(y_test)

    r2 = r2_score(actual, predictions)
    rmse = np.sqrt(mean_squared_error(actual, predictions))
    mae = mean_absolute_error(actual, predictions)

    results.append(
        {
            "model": model_name,
            "R2": r2,
            "RMSE_TL_m2": rmse,
            "MAE_TL_m2": mae,
            "best_cv_log_RMSE": -search.best_score_,
            "best_parameters": str(search.best_params_),
        }
    )
    trained_models[model_name] = best_model

    joblib.dump(best_model, OUTPUT_DIR / f"{model_name.lower()}_model.joblib")

    print(f"R²: {r2:.4f}")
    print(f"RMSE: {rmse:,.2f} TL/m²")
    print(f"MAE: {mae:,.2f} TL/m²")
    print("En iyi parametreler:", search.best_params_)

    # Kamuya açık olabilecek tahmin çıktısında ilan kimliği, koordinat
    # veya mekânsal blok kodu bulunmaz.
    prediction_df = pd.DataFrame(
        {
            "actual_unit_tl_m2": actual,
            "predicted_unit_tl_m2": predictions,
            "error_tl_m2": predictions - actual,
        }
    )
    prediction_df.to_csv(
        OUTPUT_DIR / f"{model_name.lower()}_predictions.csv",
        index=False,
        encoding="utf-8-sig",
    )

# --------------------------------------------------
# MODEL COMPARISON
# --------------------------------------------------

results_df = pd.DataFrame(results).sort_values("RMSE_TL_m2")
results_df.to_csv(
    OUTPUT_DIR / "model_comparison.csv",
    index=False,
    encoding="utf-8-sig",
)

print("\n" + "=" * 55)
print("MODEL KARŞILAŞTIRMASI")
print("=" * 55)
print(
    results_df[["model", "R2", "RMSE_TL_m2", "MAE_TL_m2"]].to_string(index=False)
)

best_model_name = results_df.iloc[0]["model"]
best_model = trained_models[best_model_name]
print(f"\nEn düşük test RMSE: {best_model_name}")

# --------------------------------------------------
# SHAP ANALYSIS
# --------------------------------------------------

print("\nSHAP analizi hazırlanıyor...")

try:
    transformed_test = best_model.named_steps["preprocessor"].transform(X_test)
    if hasattr(transformed_test, "toarray"):
        transformed_test = transformed_test.toarray()

    feature_names = best_model.named_steps["preprocessor"].get_feature_names_out()
    estimator = best_model.named_steps["model"]
    explainer = shap.TreeExplainer(estimator)
    shap_values = explainer.shap_values(transformed_test)
    shap_importance = np.abs(shap_values).mean(axis=0)

    shap_df = pd.DataFrame(
        {
            "feature": feature_names,
            "mean_abs_shap": shap_importance,
        }
    ).sort_values("mean_abs_shap", ascending=False)

    shap_df.to_csv(
        OUTPUT_DIR / "shap_feature_importance.csv",
        index=False,
        encoding="utf-8-sig",
    )
    print("\nEn önemli 15 değişken:")
    print(shap_df.head(15).to_string(index=False))

except Exception as exc:
    print("SHAP analizi tamamlanamadı:", repr(exc))
    print("Model sonuçları kaydedildi; SHAP daha sonra ayrıca çalıştırılabilir.")

# --------------------------------------------------
# RUN SUMMARY
# --------------------------------------------------

summary = {
    "total_records": int(len(df)),
    "feature_count": int(len(feature_columns)),
    "numeric_features": numeric_features,
    "categorical_features": categorical_features,
    "block_size_meters": BLOCK_SIZE_METERS,
    "spatial_block_count": int(len(unique_blocks)),
    "train_records": int(len(train_idx)),
    "test_records": int(len(test_idx)),
    "group_kfold_splits": int(n_splits),
    "random_state": RANDOM_STATE,
    "best_model": best_model_name,
    "target": TARGET,
    "target_transform": "log1p",
    # Kaynak dosyanın yerel yolu ve kişisel kullanıcı klasörü kaydedilmez.
}

with open(OUTPUT_DIR / "training_summary.json", "w", encoding="utf-8") as summary_file:
    json.dump(summary, summary_file, ensure_ascii=False, indent=4)

print("\nİŞLEM TAMAMLANDI.")
print(f"Çıktı klasörü: {OUTPUT_DIR}")
print("Not: Tahmin çıktıları ilan numarası, koordinat veya mekânsal blok kodu içermez.")
