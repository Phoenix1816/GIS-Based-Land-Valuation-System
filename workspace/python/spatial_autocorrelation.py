
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt

from libpysal.weights import KNN
from esda.moran import Moran, Moran_Local

warnings.filterwarnings("ignore")

# --------------------------------------------------
# PATHS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = BASE_DIR / "outputs" / "gis" / "value_points.gpkg"
OUTPUT_DIR = BASE_DIR / "outputs" / "statistics"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET = "unit_tl_m2"
K_NEIGHBORS = 8
PERMUTATIONS = 999
RANDOM_STATE = 42

# --------------------------------------------------
# LOAD DATA - READ ONLY
# --------------------------------------------------

print("Veri okunuyor...")

gdf = gpd.read_file(
    INPUT_FILE,
    layer="value_points"
)

print("Kayıt sayısı:", len(gdf))
print("CRS:", gdf.crs)

if gdf.crs is None:
    raise ValueError("Katmanın CRS bilgisi bulunamadı.")

if gdf.crs.is_geographic:
    raise ValueError(
        "KNN mesafe hesabı için metrik projeksiyon gerekli. "
        "EPSG:32636 bekleniyor."
    )

gdf[TARGET] = pd.to_numeric(
    gdf[TARGET],
    errors="coerce"
)

gdf = gdf[
    gdf.geometry.notna()
    & ~gdf.geometry.is_empty
    & gdf[TARGET].notna()
    & (gdf[TARGET] > 0)
].copy()

gdf = gdf.reset_index(drop=True)

if len(gdf) <= K_NEIGHBORS:
    raise ValueError("K komşu sayısı kayıt sayısından küçük olmalı.")

print("Analize dahil edilen kayıt:", len(gdf))

# --------------------------------------------------
# SPATIAL WEIGHTS
# --------------------------------------------------

print("\nKNN ağırlık matrisi oluşturuluyor...")

coords = np.column_stack([
    gdf.geometry.x,
    gdf.geometry.y
])

weights = KNN.from_array(
    coords,
    k=K_NEIGHBORS
)

weights.transform = "R"

print("Komşu sayısı:", K_NEIGHBORS)
print("Ağırlık matrisi hazır.")

# --------------------------------------------------
# GLOBAL MORAN'S I
# --------------------------------------------------

print("\nGlobal Moran's I hesaplanıyor...")

values = gdf[TARGET].to_numpy(dtype=float)

moran = Moran(
    values,
    weights,
    transformation="r",
    permutations=PERMUTATIONS
)

print("\nGLOBAL MORAN'S I")
print("-------------------------")
print("Moran's I:", round(moran.I, 6))
print("Expected I:", round(moran.EI, 6))
print("Z-score:", round(moran.z_norm, 6))
print("Permutation p-value:", round(moran.p_sim, 6))

global_result = pd.DataFrame([{
    "variable": TARGET,
    "method": "KNN",
    "k_neighbors": K_NEIGHBORS,
    "permutations": PERMUTATIONS,
    "moran_i": moran.I,
    "expected_i": moran.EI,
    "z_score": moran.z_norm,
    "p_value": moran.p_sim,
    "n": len(gdf)
}])

global_result.to_csv(
    OUTPUT_DIR / "global_morans_i.csv",
    index=False,
    encoding="utf-8-sig"
)

# --------------------------------------------------
# LOCAL MORAN'S I - LISA
# --------------------------------------------------

print("\nLocal Moran's I hesaplanıyor...")

local = Moran_Local(
    values,
    weights,
    transformation="r",
    permutations=PERMUTATIONS,
    seed=RANDOM_STATE
)

gdf["local_moran_i"] = local.Is
gdf["lisa_p_value"] = local.p_sim
gdf["lisa_q"] = local.q

# Quadrant classification:
# 1 = High-High
# 2 = Low-High
# 3 = Low-Low
# 4 = High-Low

quadrant_labels = {
    1: "High-High",
    2: "Low-High",
    3: "Low-Low",
    4: "High-Low"
}

gdf["lisa_cluster"] = (
    pd.Series(local.q, index=gdf.index)
    .map(quadrant_labels)
)

# Significance filter
gdf["lisa_significant"] = (
    gdf["lisa_p_value"] < 0.05
)

gdf.loc[
    ~gdf["lisa_significant"],
    "lisa_cluster"
] = "Not Significant"

# --------------------------------------------------
# SAVE LISA RESULTS
# --------------------------------------------------

lisa_columns = [
    "listing_no",
    TARGET,
    "local_moran_i",
    "lisa_p_value",
    "lisa_q",
    "lisa_cluster",
    "lisa_significant"
]

lisa_columns = [
    c for c in lisa_columns
    if c in gdf.columns
]

gdf[lisa_columns].to_csv(
    OUTPUT_DIR / "lisa_results.csv",
    index=False,
    encoding="utf-8-sig"
)

gdf.to_file(
    OUTPUT_DIR / "lisa_results.gpkg",
    layer="lisa_results",
    driver="GPKG"
)

# --------------------------------------------------
# SUMMARY
# --------------------------------------------------

print("\nLISA KÜME DAĞILIMI")
print("-------------------------")

print(
    gdf["lisa_cluster"]
    .value_counts()
    .to_string()
)

print("\nAnlamlı LISA kayıtları:",
      int(gdf["lisa_significant"].sum()))

# --------------------------------------------------
# MAP
# --------------------------------------------------

print("\nLISA haritası oluşturuluyor...")

fig, ax = plt.subplots(figsize=(12, 10))

gdf.plot(
    column="lisa_cluster",
    categorical=True,
    legend=True,
    markersize=35,
    ax=ax
)

ax.set_title(
    "Local Moran's I (LISA) - Land Price Clusters",
    fontsize=14
)

ax.set_axis_off()

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "lisa_cluster_map.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close()

# --------------------------------------------------
# GLOBAL SUMMARY
# --------------------------------------------------

summary_path = OUTPUT_DIR / "spatial_autocorrelation_summary.txt"

with open(summary_path, "w", encoding="utf-8") as f:
    f.write("SPATIAL AUTOCORRELATION ANALYSIS\n")
    f.write("================================\n\n")
    f.write(f"Records: {len(gdf)}\n")
    f.write(f"CRS: {gdf.crs}\n")
    f.write(f"Variable: {TARGET}\n")
    f.write(f"Method: KNN, k={K_NEIGHBORS}\n")
    f.write(f"Permutations: {PERMUTATIONS}\n\n")
    f.write(f"Global Moran's I: {moran.I:.6f}\n")
    f.write(f"Expected I: {moran.EI:.6f}\n")
    f.write(f"Z-score: {moran.z_norm:.6f}\n")
    f.write(f"Permutation p-value: {moran.p_sim:.6f}\n\n")
    f.write("LISA CLUSTER COUNTS\n")
    f.write("-------------------\n")
    f.write(gdf["lisa_cluster"].value_counts().to_string())

print("\nANALİZ TAMAMLANDI.")
print("Çıktı klasörü:", OUTPUT_DIR)
