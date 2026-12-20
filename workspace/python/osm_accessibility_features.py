
from pathlib import Path
from datetime import datetime, timezone
import json
import warnings

import osmnx as ox
import pandas as pd
import geopandas as gpd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = ROOT / "outputs" / "gis" / "value_points.gpkg"
OUTPUT_DIR = ROOT / "outputs" / "features"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "osm_accessibility_features.csv"
OUTPUT_JSON = OUTPUT_DIR / "osm_metadata.json"

CRS_METRIC = "EPSG:32636"
CRS_GEOGRAPHIC = "EPSG:4326"

STUDY_BUFFER_METERS = 3000

# OSMnx configuration
ox.settings.use_cache = True
ox.settings.cache_folder = str(OUTPUT_DIR / "osmnx_cache")
ox.settings.timeout = 180
ox.settings.overpass_rate_limit = True


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def clean_geometries(gdf):

    if gdf is None or gdf.empty:
        return gpd.GeoDataFrame(
            geometry=[],
            crs=CRS_METRIC
        )

    gdf = gdf[gdf.geometry.notna()].copy()

    gdf = gdf[
        ~gdf.geometry.is_empty
    ].copy()

    gdf = gdf[
        gdf.geometry.is_valid
    ].copy()

    return gdf


def nearest_distance(point, geometries):

    if geometries is None or geometries.empty:
        return float("nan")

    distances = geometries.distance(point)

    if distances.empty:
        return float("nan")

    result = distances.min()

    return float(result) if pd.notna(result) else float("nan")


def get_tag_values(value):

    if isinstance(value, list):
        return value

    if isinstance(value, tuple):
        return list(value)

    if pd.isna(value):
        return []

    return [value]


# --------------------------------------------------
# 1. READ LISTING POINTS
# --------------------------------------------------

print("[1/8] Reading listing points...")

points = gpd.read_file(INPUT_FILE)

required = [
    "listing_id",
    "latitude",
    "longitude"
]

missing = [
    col for col in required
    if col not in points.columns
]

if missing:
    raise ValueError(f"Missing columns: {missing}")

points = points.dropna(
    subset=["listing_id", "latitude", "longitude"]
).copy()

if points["listing_id"].duplicated().any():
    raise ValueError("Duplicate listing_id detected.")

points = points.to_crs(CRS_METRIC)

print(f"Loaded {len(points)} listing points.")


# --------------------------------------------------
# 2. CREATE STUDY AREA
# --------------------------------------------------

print("[2/8] Creating OSM study area...")

study_area_metric = (
    points.geometry
    .union_all()
    .convex_hull
    .buffer(STUDY_BUFFER_METERS)
)

study_area_geo = (
    gpd.GeoSeries(
        [study_area_metric],
        crs=CRS_METRIC
    )
    .to_crs(CRS_GEOGRAPHIC)
    .iloc[0]
)

print("Study area created.")


# --------------------------------------------------
# 3. DOWNLOAD OSM FEATURES
# --------------------------------------------------

print("[3/8] Downloading OSM infrastructure features...")

tags = {
    "amenity": [
        "school",
        "kindergarten",
        "college",
        "university",
        "hospital",
        "clinic"
    ],
    "leisure": [
        "park"
    ],
    "public_transport": [
        "platform",
        "stop_position"
    ],
    "highway": [
        "bus_stop"
    ],
    "railway": [
        "station",
        "tram_stop",
        "halt"
    ],
    "natural": [
        "water"
    ],
    "waterway": [
        "river",
        "stream",
        "canal"
    ],
    "water": [
        "lake",
        "pond",
        "reservoir"
    ]
}

osm_features = ox.features_from_polygon(
    study_area_geo,
    tags
)

osm_features = clean_geometries(osm_features)

print(f"OSM features downloaded: {len(osm_features)}")


# --------------------------------------------------
# 4. PROJECT OSM FEATURES
# --------------------------------------------------

print("[4/8] Projecting OSM geometries...")

osm_features = osm_features.to_crs(CRS_METRIC)

print("OSM features projected to EPSG:32636.")


# --------------------------------------------------
# 5. CLASSIFY FEATURES
# --------------------------------------------------

print("[5/8] Classifying infrastructure categories...")


def has_tag(row, key, allowed_values):

    values = get_tag_values(row.get(key))

    return any(
        str(value) in allowed_values
        for value in values
    )


school_values = {
    "school",
    "kindergarten",
    "college",
    "university"
}

hospital_values = {
    "hospital",
    "clinic"
}

transit_public_values = {
    "platform",
    "stop_position"
}

transit_rail_values = {
    "station",
    "tram_stop",
    "halt"
}

waterway_values = {
    "river",
    "stream",
    "canal"
}

water_values = {
    "water",
    "lake",
    "pond",
    "reservoir"
}

categories = {
    "school": [],
    "hospital": [],
    "park": [],
    "transit": [],
    "water": []
}

for _, row in osm_features.iterrows():

    geom = row.geometry

    if has_tag(row, "amenity", school_values):
        categories["school"].append(geom)

    if has_tag(row, "amenity", hospital_values):
        categories["hospital"].append(geom)

    if has_tag(row, "leisure", {"park"}):
        categories["park"].append(geom)

    if (
        has_tag(row, "highway", {"bus_stop"})
        or has_tag(row, "public_transport", transit_public_values)
        or has_tag(row, "railway", transit_rail_values)
    ):
        categories["transit"].append(geom)

    if (
        has_tag(row, "natural", {"water"})
        or has_tag(row, "waterway", waterway_values)
        or has_tag(row, "water", water_values)
    ):
        categories["water"].append(geom)


category_geometries = {}

for category, geometries in categories.items():

    category_geometries[category] = gpd.GeoSeries(
        geometries,
        crs=CRS_METRIC
    )

    print(
        f"{category}: {len(geometries)} geometries"
    )


# --------------------------------------------------
# 6. DOWNLOAD ROAD NETWORK
# --------------------------------------------------

print("[6/8] Downloading road network...")

graph = ox.graph_from_polygon(
    study_area_geo,
    network_type="drive",
    simplify=True,
    retain_all=True
)

nodes, edges = ox.graph_to_gdfs(
    graph,
    nodes=True,
    edges=True
)

edges = clean_geometries(edges)

edges = edges.to_crs(CRS_METRIC)

print(f"Road edges: {len(edges)}")


# Major road classification
major_road_types = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link"
}


def is_major_road(value):

    values = get_tag_values(value)

    return any(
        str(v) in major_road_types
        for v in values
    )


major_edges = edges[
    edges["highway"].apply(is_major_road)
].copy()

print(f"Major road edges: {len(major_edges)}")


# --------------------------------------------------
# 7. CALCULATE DISTANCES
# --------------------------------------------------

print("[7/8] Calculating nearest distances...")

records = []

for index, row in points.iterrows():

    point = row.geometry

    record = {
        "listing_id": int(row["listing_id"]),

        "dist_nearest_road_m": nearest_distance(
            point,
            edges.geometry
        ),

        "dist_major_road_m": nearest_distance(
            point,
            major_edges.geometry
        ),

        "dist_transit_m": nearest_distance(
            point,
            category_geometries["transit"]
        ),

        "dist_school_m": nearest_distance(
            point,
            category_geometries["school"]
        ),

        "dist_hospital_m": nearest_distance(
            point,
            category_geometries["hospital"]
        ),

        "dist_park_m": nearest_distance(
            point,
            category_geometries["park"]
        ),

        "dist_water_m": nearest_distance(
            point,
            category_geometries["water"]
        )
    }

    records.append(record)

    if (len(records) % 25 == 0):
        print(f"Processed {len(records)}/{len(points)}")


# --------------------------------------------------
# 8. VALIDATE AND SAVE
# --------------------------------------------------

print("[8/8] Validating and saving...")

df = pd.DataFrame(records)

df = df.sort_values(
    "listing_id"
).reset_index(drop=True)

if df["listing_id"].duplicated().any():
    raise RuntimeError("Duplicate listing_id in output.")

if len(df) != len(points):
    raise RuntimeError(
        f"Record mismatch: input={len(points)}, output={len(df)}"
    )

distance_columns = [
    "dist_nearest_road_m",
    "dist_major_road_m",
    "dist_transit_m",
    "dist_school_m",
    "dist_hospital_m",
    "dist_park_m",
    "dist_water_m"
]

if (df[distance_columns].dropna() < 0).any().any():
    raise RuntimeError("Negative distance detected.")


df.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

metadata = {
    "source": "OpenStreetMap",
    "library": "OSMnx",
    "osmnx_version": ox.__version__,
    "distance_crs": CRS_METRIC,
    "study_area_buffer_m": STUDY_BUFFER_METERS,
    "input_listing_count": len(points),
    "output_listing_count": len(df),
    "osm_feature_count": len(osm_features),
    "road_edge_count": len(edges),
    "major_road_edge_count": len(major_edges),
    "category_feature_counts": {
        key: len(value)
        for key, value in categories.items()
    },
    "distance_columns": distance_columns,
    "created_at_utc": datetime.now(
        timezone.utc
    ).isoformat(),
    "missing_distance_policy": (
        "Missing OSM categories remain null; "
        "zero distances are not imputed."
    )
}

with open(
    OUTPUT_JSON,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        metadata,
        f,
        indent=4,
        ensure_ascii=False
    )


print("\n" + "=" * 50)
print("OSM ACCESSIBILITY EXTRACTION COMPLETE")
print("=" * 50)

print(f"Output: {OUTPUT_CSV}")
print(f"Metadata: {OUTPUT_JSON}")

print(f"Listings: {len(df)}")

print("\nDistance summary (meters):")

print(
    df[distance_columns]
    .describe()
    .round(2)
    .to_string()
)

print("\nMissing values:")

print(
    df[distance_columns]
    .isna()
    .sum()
    .to_string()
)

print("\nProcess completed.")
