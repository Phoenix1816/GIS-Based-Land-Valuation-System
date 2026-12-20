
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "outputs" / "models"

print("=" * 70)
print("MODEL PREDICTION FILE INSPECTION")
print("=" * 70)

for path in sorted(MODEL_DIR.rglob("*.csv")):

    if "shap" in str(path).lower():
        continue

    try:
        df = pd.read_csv(path, nrows=5)

        columns = list(df.columns)

        prediction_related = [
            c for c in columns
            if any(
                word in c.lower()
                for word in [
                    "listing",
                    "actual",
                    "true",
                    "target",
                    "pred",
                    "price",
                    "model"
                ]
            )
        ]

        if prediction_related:
            print(f"\nFILE: {path.relative_to(ROOT)}")
            print("COLUMNS:", columns)
            print("\nSAMPLE:")
            print(df[prediction_related].head(3).to_string(index=False))

    except Exception as error:
        print(f"\nCould not read: {path.name}")
        print("Error:", error)

print("\n" + "=" * 70)
print("INSPECTION COMPLETE")
print("=" * 70)
