
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
INPUT_FILE = BASE_DIR / "outputs" / "models" / "shap_feature_importance.csv"
OUTPUT_FILE = BASE_DIR / "outputs" / "maps" / "shap_feature_importance.png"

# CSV dosyasını oku
df = pd.read_csv(INPUT_FILE)

# İlk 15 özelliği al
df = df.sort_values("mean_abs_shap", ascending=True).tail(15)

# Daha okunabilir etiketler
def clean_feature(name):
    name = name.replace("categorical__", "")
    name = name.replace("numeric__", "")
    name = name.replace("_", " ")
    return name

df["feature_label"] = df["feature"].apply(clean_feature)

plt.figure(figsize=(12, 8))
plt.barh(df["feature_label"], df["mean_abs_shap"])

plt.xlabel("Mean Absolute SHAP Value")
plt.ylabel("Feature")
plt.title("XGBoost Feature Importance (SHAP)")
plt.tight_layout()

OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
plt.savefig(OUTPUT_FILE, dpi=300, bbox_inches="tight")
plt.close()

print(f"SHAP plot saved: {OUTPUT_FILE}")
print("Top 15 features:")
print(df[["feature", "mean_abs_shap"]].sort_values(
    "mean_abs_shap", ascending=False
).to_string(index=False))
