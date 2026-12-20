
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "outputs" / "models"
MAP_DIR = PROJECT_ROOT / "outputs" / "maps"

MAP_DIR.mkdir(parents=True, exist_ok=True)

# Load XGBoost test predictions
pred_file = MODEL_DIR / "xgboost_predictions.csv"
df = pd.read_csv(pred_file)

required = [
    "actual_unit_tl_m2",
    "predicted_unit_tl_m2",
    "error_tl_m2"
]

missing = [c for c in required if c not in df.columns]
if missing:
    raise ValueError(f"Missing columns: {missing}")

df = df.dropna(subset=required).copy()

actual = df["actual_unit_tl_m2"]
predicted = df["predicted_unit_tl_m2"]
errors = df["error_tl_m2"]

# 1. Actual vs Predicted
plt.figure(figsize=(8, 7))
plt.scatter(actual, predicted, alpha=0.8)

limit = max(actual.max(), predicted.max())
plt.plot([0, limit], [0, limit], linestyle="--")

plt.xlabel("Actual Price (TL/m²)")
plt.ylabel("Predicted Price (TL/m²)")
plt.title("XGBoost: Actual vs Predicted Land Prices")
plt.grid(alpha=0.25)
plt.tight_layout()
plt.savefig(
    MAP_DIR / "xgboost_actual_vs_predicted.png",
    dpi=300
)
plt.close()

# 2. Residual Plot
plt.figure(figsize=(8, 6))
plt.scatter(predicted, errors, alpha=0.8)
plt.axhline(0, linestyle="--")

plt.xlabel("Predicted Price (TL/m²)")
plt.ylabel("Prediction Error (TL/m²)")
plt.title("XGBoost Residual Analysis")
plt.grid(alpha=0.25)
plt.tight_layout()
plt.savefig(
    MAP_DIR / "xgboost_residual_plot.png",
    dpi=300
)
plt.close()

# 3. Model Comparison
comparison_file = MODEL_DIR / "model_comparison.csv"
comparison = pd.read_csv(comparison_file)

print("\nMODEL COMPARISON COLUMNS:")
print(comparison.columns.tolist())

print("\nXGBOOST TEST RECORDS:", len(df))
print("MEAN ABSOLUTE ERROR:", round(errors.abs().mean(), 2))
print("ROOT MEAN SQUARED ERROR:",
      round(np.sqrt((errors ** 2).mean()), 2))

print("\nSaved:")
print(MAP_DIR / "xgboost_actual_vs_predicted.png")
print(MAP_DIR / "xgboost_residual_plot.png")
