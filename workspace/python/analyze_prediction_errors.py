
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "outputs" / "models" / "environmental"
    / "comparison" / "matched_predictions.csv"
)

OUTPUT = (
    ROOT / "outputs" / "models" / "environmental"
    / "comparison" / "error_analysis"
)

OUTPUT.mkdir(parents=True, exist_ok=True)

print("[1/6] Loading matched predictions...")

df = pd.read_csv(INPUT)

required = [
    "listing_id",
    "actual_tl_m2",
    "baseline_predicted",
    "environmental_predicted"
]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Missing columns: {missing}")

# -----------------------------------------------------
# 1. Calculate errors
# -----------------------------------------------------

print("[2/6] Calculating individual prediction errors...")

df["baseline_error"] = (
    df["actual_tl_m2"] - df["baseline_predicted"]
)

df["environmental_error"] = (
    df["actual_tl_m2"] - df["environmental_predicted"]
)

df["baseline_abs_error"] = df["baseline_error"].abs()

df["environmental_abs_error"] = (
    df["environmental_error"].abs()
)

# Negative means environmental model has lower error.
df["error_difference"] = (
    df["environmental_abs_error"]
    - df["baseline_abs_error"]
)

df["improvement_tl_m2"] = (
    df["baseline_abs_error"]
    - df["environmental_abs_error"]
)

df["better_model"] = np.where(
    df["improvement_tl_m2"] > 0,
    "Environmental",
    np.where(
        df["improvement_tl_m2"] < 0,
        "Baseline",
        "Equal"
    )
)

df["baseline_percentage_error"] = (
    df["baseline_abs_error"]
    / df["actual_tl_m2"].abs().replace(0, np.nan)
) * 100

df["environmental_percentage_error"] = (
    df["environmental_abs_error"]
    / df["actual_tl_m2"].abs().replace(0, np.nan)
) * 100

# -----------------------------------------------------
# 2. Summary
# -----------------------------------------------------

print("[3/6] Creating summary...")

environmental_better = int(
    (df["better_model"] == "Environmental").sum()
)

baseline_better = int(
    (df["better_model"] == "Baseline").sum()
)

equal = int(
    (df["better_model"] == "Equal").sum()
)

summary = {
    "test_records": len(df),
    "environmental_better_records": environmental_better,
    "baseline_better_records": baseline_better,
    "equal_records": equal,
    "environmental_better_pct": (
        environmental_better / len(df) * 100
    ),
    "baseline_better_pct": (
        baseline_better / len(df) * 100
    ),
    "baseline_mean_absolute_error": (
        df["baseline_abs_error"].mean()
    ),
    "environmental_mean_absolute_error": (
        df["environmental_abs_error"].mean()
    ),
    "baseline_median_absolute_error": (
        df["baseline_abs_error"].median()
    ),
    "environmental_median_absolute_error": (
        df["environmental_abs_error"].median()
    ),
    "baseline_max_absolute_error": (
        df["baseline_abs_error"].max()
    ),
    "environmental_max_absolute_error": (
        df["environmental_abs_error"].max()
    )
}

print("\nRECORD-LEVEL COMPARISON")
print("-" * 55)

for key, value in summary.items():
    if isinstance(value, float):
        print(f"{key}: {value:.3f}")
    else:
        print(f"{key}: {value}")

# -----------------------------------------------------
# 3. Best and worst cases
# -----------------------------------------------------

print("\n[4/6] Identifying best and worst cases...")

best_environmental = df.sort_values(
    "improvement_tl_m2",
    ascending=False
).head(10)

worst_environmental = df.sort_values(
    "improvement_tl_m2",
    ascending=True
).head(10)

columns = [
    "listing_id",
    "actual_tl_m2",
    "baseline_predicted",
    "environmental_predicted",
    "baseline_abs_error",
    "environmental_abs_error",
    "improvement_tl_m2",
    "better_model"
]

best_environmental[columns].to_csv(
    OUTPUT / "top_environmental_improvements.csv",
    index=False,
    encoding="utf-8-sig"
)

worst_environmental[columns].to_csv(
    OUTPUT / "top_environmental_regressions.csv",
    index=False,
    encoding="utf-8-sig"
)

df[columns].sort_values(
    "listing_id"
).to_csv(
    OUTPUT / "record_level_error_analysis.csv",
    index=False,
    encoding="utf-8-sig"
)

# -----------------------------------------------------
# 4. Error comparison chart
# -----------------------------------------------------

print("[5/6] Creating visualizations...")

plt.figure(figsize=(10, 6))

plt.scatter(
    df["baseline_abs_error"],
    df["environmental_abs_error"],
    alpha=0.8
)

max_error = max(
    df["baseline_abs_error"].max(),
    df["environmental_abs_error"].max()
)

plt.plot(
    [0, max_error],
    [0, max_error],
    linestyle="--"
)

plt.xlabel("Baseline absolute error (TL/m²)")
plt.ylabel("Environmental absolute error (TL/m²)")
plt.title("Baseline vs Environmental Model: Individual Errors")
plt.grid(alpha=0.25)
plt.tight_layout()

plt.savefig(
    OUTPUT / "individual_error_comparison.png",
    dpi=300
)

plt.close()

# -----------------------------------------------------
# 5. Improvement distribution
# -----------------------------------------------------

plt.figure(figsize=(10, 6))

sorted_df = df.sort_values("improvement_tl_m2")

plt.barh(
    sorted_df["listing_id"].astype(str),
    sorted_df["improvement_tl_m2"]
)

plt.axvline(0, linestyle="--")

plt.xlabel(
    "Improvement in absolute error (TL/m²)"
)

plt.ylabel("Listing ID")

plt.title(
    "Environmental Model Improvement by Listing"
)

plt.tight_layout()

plt.savefig(
    OUTPUT / "improvement_by_listing.png",
    dpi=300
)

plt.close()

# -----------------------------------------------------
# 6. Save text report
# -----------------------------------------------------

print("[6/6] Saving report...")

report = f"""
RECORD-LEVEL MODEL ERROR ANALYSIS
================================

Test records: {len(df)}

Environmental model better:
{environmental_better} ({environmental_better / len(df) * 100:.2f}%)

Baseline model better:
{baseline_better} ({baseline_better / len(df) * 100:.2f}%)

Equal:
{equal}

BASELINE MODEL
Mean absolute error:
{df['baseline_abs_error'].mean():.2f} TL/m2

Median absolute error:
{df['baseline_abs_error'].median():.2f} TL/m2

Maximum absolute error:
{df['baseline_abs_error'].max():.2f} TL/m2

ENVIRONMENTAL MODEL
Mean absolute error:
{df['environmental_abs_error'].mean():.2f} TL/m2

Median absolute error:
{df['environmental_abs_error'].median():.2f} TL/m2

Maximum absolute error:
{df['environmental_abs_error'].max():.2f} TL/m2

Interpretation:
A positive improvement means the environmental model
reduced the absolute prediction error.

A negative improvement means the baseline model
performed better for that listing.

This analysis describes the current 33-record test set.
It does not establish generalization to all land listings.
"""

with open(
    OUTPUT / "error_analysis_summary.txt",
    "w",
    encoding="utf-8"
) as file:
    file.write(report)

print("\n" + "=" * 60)
print("ERROR ANALYSIS COMPLETED")
print("=" * 60)
print("Output:", OUTPUT)
print("Original datasets and models were not modified.")
