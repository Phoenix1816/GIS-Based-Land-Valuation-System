
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "outputs" / "models" / "environmental"
    / "comparison" / "matched_predictions.csv"
)

OUTPUT = (
    ROOT / "outputs" / "models" / "environmental"
    / "comparison" / "statistical_analysis"
)

OUTPUT.mkdir(parents=True, exist_ok=True)

SEED = 42
BOOTSTRAP_ITERATIONS = 20000

print("[1/5] Loading matched predictions...")

df = pd.read_csv(INPUT)

baseline_error = (
    df["actual_tl_m2"] - df["baseline_predicted"]
).abs().to_numpy()

environmental_error = (
    df["actual_tl_m2"] - df["environmental_predicted"]
).abs().to_numpy()

if len(df) != 33:
    print("WARNING: Expected 33 test records, found", len(df))

# Positive difference favors environmental model.
paired_difference = baseline_error - environmental_error

observed_difference = paired_difference.mean()

print("[2/5] Calculating paired error difference...")

print("Mean MAE improvement (TL/m²):", round(observed_difference, 3))
print(
    "Median paired improvement (TL/m²):",
    round(float(np.median(paired_difference)), 3)
)

# -----------------------------------------------------
# Paired bootstrap confidence interval
# -----------------------------------------------------

print("[3/5] Running paired bootstrap...")

rng = np.random.default_rng(SEED)

bootstrap_means = np.empty(BOOTSTRAP_ITERATIONS)

n = len(paired_difference)

for i in range(BOOTSTRAP_ITERATIONS):
    sample_indices = rng.integers(0, n, size=n)
    bootstrap_means[i] = paired_difference[
        sample_indices
    ].mean()

ci_lower, ci_upper = np.percentile(
    bootstrap_means,
    [2.5, 97.5]
)

# -----------------------------------------------------
# Wilcoxon signed-rank test
# -----------------------------------------------------

print("[4/5] Running Wilcoxon signed-rank test...")

if np.allclose(paired_difference, 0):
    statistic = 0.0
    p_value = 1.0
else:
    test = wilcoxon(
        baseline_error,
        environmental_error,
        alternative="two-sided",
        method="auto"
    )
    statistic = float(test.statistic)
    p_value = float(test.pvalue)

# -----------------------------------------------------
# Save results
# -----------------------------------------------------

print("[5/5] Saving statistical report...")

if ci_lower > 0:
    bootstrap_interpretation = (
        "The 95% bootstrap interval favors the environmental model."
    )
elif ci_upper < 0:
    bootstrap_interpretation = (
        "The 95% bootstrap interval favors the baseline model."
    )
else:
    bootstrap_interpretation = (
        "The 95% bootstrap interval includes zero; "
        "the direction of the difference is uncertain."
    )

if p_value < 0.05:
    wilcoxon_interpretation = (
        "The paired difference is statistically significant "
        "at the 0.05 level."
    )
else:
    wilcoxon_interpretation = (
        "No statistically significant paired difference "
        "was detected at the 0.05 level."
    )

report = f"""
PAIRED STATISTICAL MODEL COMPARISON
==================================

Test records: {n}

Positive improvement means lower absolute error
for the environmental model.

Mean paired MAE improvement:
{observed_difference:.4f} TL/m²

95% paired bootstrap confidence interval:
[{ci_lower:.4f}, {ci_upper:.4f}] TL/m²

Bootstrap iterations:
{BOOTSTRAP_ITERATIONS}

Bootstrap interpretation:
{bootstrap_interpretation}

Wilcoxon signed-rank statistic:
{statistic:.4f}

Wilcoxon p-value:
{p_value:.6f}

Wilcoxon interpretation:
{wilcoxon_interpretation}

IMPORTANT:
This is an exploratory comparison on a test set
of only {n} records. It does not establish that
environmental features cause better predictions
or guarantee performance on new listings.
"""

with open(
    OUTPUT / "paired_statistical_report.txt",
    "w",
    encoding="utf-8"
) as file:
    file.write(report)

pd.DataFrame({
    "listing_id": df["listing_id"],
    "baseline_absolute_error": baseline_error,
    "environmental_absolute_error": environmental_error,
    "baseline_minus_environmental_error": paired_difference
}).to_csv(
    OUTPUT / "paired_error_differences.csv",
    index=False,
    encoding="utf-8-sig"
)

print("\n" + "=" * 60)
print("STATISTICAL COMPARISON COMPLETED")
print("=" * 60)

print(f"Mean MAE improvement: {observed_difference:.2f} TL/m²")
print(f"95% bootstrap CI: [{ci_lower:.2f}, {ci_upper:.2f}]")
print(f"Wilcoxon p-value: {p_value:.6f}")
print(bootstrap_interpretation)
print(wilcoxon_interpretation)
print("\nOutput:", OUTPUT)
