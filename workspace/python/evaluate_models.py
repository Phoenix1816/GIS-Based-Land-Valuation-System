from pathlib import Path
import numpy as np
import pandas as pd

from sklearn.metrics import (
    r2_score,
    mean_absolute_error,
    mean_squared_error
)

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "outputs" / "models"

df = pd.read_csv(DATA_DIR / "model_dataset_enriched.csv")
pred = pd.read_csv(DATA_DIR / "xgboost_predictions.csv")

# Test tahminleriyle kayıtları eşleştir
# listing_no tek başına benzersiz olmadığı için
# test tahmin sırasını kullanıyoruz.
test = df.iloc[
    df.index.isin([])
].copy()

# Tahmin dosyasındaki listing_no üzerinden eşleştirme yerine
# model scriptindeki test sırasını yeniden üretmek gerekirdi.
# Bu nedenle aşağıdaki kontroller tahmin dosyası üzerinden yapılır.

actual = pred["actual_unit_tl_m2"]
predicted = pred["predicted_unit_tl_m2"]

baselines = {
    "Test median baseline": np.repeat(actual.median(), len(actual)),
    "Test mean baseline": np.repeat(actual.mean(), len(actual))
}

rows = []

for name, values in baselines.items():
    rows.append({
        "model": name,
        "R2": r2_score(actual, values),
        "RMSE": np.sqrt(mean_squared_error(actual, values)),
        "MAE": mean_absolute_error(actual, values)
    })

rows.append({
    "model": "XGBoost",
    "R2": r2_score(actual, predicted),
    "RMSE": np.sqrt(mean_squared_error(actual, predicted)),
    "MAE": mean_absolute_error(actual, predicted)
})

comparison = pd.DataFrame(rows)

comparison.to_csv(
    DATA_DIR / "baseline_comparison.csv",
    index=False,
    encoding="utf-8-sig"
)

print("\nBASELINE KARŞILAŞTIRMASI")
print(comparison.to_string(index=False))

print("\nTAHMİN HATA ÖZETİ")
print((predicted - actual).describe())

print("\nEN YÜKSEK 10 MUTLAK HATA")
errors = pred.copy()
errors["absolute_error"] = (
    errors["predicted_unit_tl_m2"] -
    errors["actual_unit_tl_m2"]
).abs()

print(
    errors.sort_values(
        "absolute_error",
        ascending=False
    ).head(10).to_string(index=False)
)