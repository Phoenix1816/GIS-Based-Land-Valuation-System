
from pathlib import Path
import geopandas as gpd

BASE = Path(__file__).resolve().parents[2]

INPUT = BASE / "outputs/gis/value_points_complete.gpkg"
OUTPUT = BASE / "outputs/gis/value_points.shp"

if OUTPUT.exists():
    raise FileExistsError("value_points.shp zaten mevcut. Üzerine yazılmadı.")

gdf = gpd.read_file(INPUT)

# Shapefile alan adları en fazla 10 karakter olabilir.
# Alan adlarını benzersiz ve anlaşılır biçimde kısalt.
rename = {
    "listing_id": "list_id",
    "listing_no": "list_no",
    "listing_date": "list_date",
    "listing_url": "list_url",
    "neighborhood": "neigh",
    "zoning_status": "zoning",
    "property_type": "prop_type",
    "area_m2": "area_m2",
    "price_tl": "price_tl",
    "unit_tl_m2": "unit_tl",
    "coordinate_source": "coord_src",
    "projected_x": "proj_x",
    "projected_y": "proj_y",
}

gdf = gdf.rename(columns=rename)

# 10 karakter sınırına göre kalan alan adlarını kısalt.
used = set()
new_names = {}

for col in gdf.columns:
    if col == "geometry":
        continue

    name = col[:10]
    counter = 1

    while name.lower() in used:
        suffix = str(counter)
        name = col[:10-len(suffix)] + suffix
        counter += 1

    used.add(name.lower())
    new_names[col] = name

gdf = gdf.rename(columns=new_names)

gdf.to_file(
    OUTPUT,
    driver="ESRI Shapefile",
    encoding="UTF-8"
)

check = gpd.read_file(OUTPUT)

print("SHP OLUŞTURULDU")
print("Kayıt:", len(check))
print("CRS:", check.crs)
print("Kolon:", len(check.columns))
print("Dosya:", OUTPUT)
