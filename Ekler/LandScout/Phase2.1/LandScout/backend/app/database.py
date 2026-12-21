import os
import sqlite3
from pathlib import Path

# Varsayılan: <LandScout>/data/listings.db ; gerçek DB için LDC_DB_PATH ortam değişkeni
DB_PATH = Path(os.environ.get("LDC_DB_PATH", Path(__file__).resolve().parents[2] / "data" / "listings.db"))

SCHEMA_VERSION = 2

# Phase 1 tablosu AYNEN korunur (IF NOT EXISTS). Yeni sütunlar MIGRATIONS ile eklenir.
SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_no TEXT, listing_date TEXT, listing_url TEXT, neighborhood TEXT,
    zoning_status TEXT, area_m2 REAL, price_tl REAL, unit_tl_m2 REAL,
    emsal TEXT, gabari TEXT, title_deed TEXT, source_type TEXT,
    latitude REAL, longitude REAL, coordinate_source TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Kadastro bilgisi (ilan başına 0..1 satır; ileride birden çok parsel için genişletilebilir)
CREATE TABLE IF NOT EXISTS cadastral_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    province TEXT, district TEXT, neighborhood TEXT,
    ada TEXT, parsel TEXT, pafta TEXT, parcel_area_m2 REAL,
    geometry_geojson TEXT,          -- EPSG:4326 GeoJSON geometri
    crs TEXT,                       -- kaynak veri CRS'i
    latitude REAL, longitude REAL,
    geometry_source TEXT, resolution_status TEXT, location_kind TEXT,
    parcel_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_cadastral_listing ON cadastral_records(listing_id);

-- Alan bazlı doğrulama üst verisi
CREATE TABLE IF NOT EXISTS field_validations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    field_name TEXT NOT NULL, field_value TEXT, raw_text TEXT,
    source TEXT, status TEXT NOT NULL, review_notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_validations_listing ON field_validations(listing_id);

-- Kullanıcının yüklediği parsel veri setleri (yerel; dışarı gönderilmez)
CREATE TABLE IF NOT EXISTS parcel_datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, kind TEXT NOT NULL,          -- geojson | shapefile
    filename TEXT, source_label TEXT NOT NULL,       -- 'User-provided GeoJSON' vb.
    crs TEXT NOT NULL, feature_count INTEGER NOT NULL, skipped_count INTEGER DEFAULT 0,
    field_mapping TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS parcels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES parcel_datasets(id) ON DELETE CASCADE,
    il TEXT, ilce TEXT, mahalle TEXT, ada TEXT, parsel TEXT, pafta TEXT, area_attr REAL,
    il_norm TEXT, ilce_norm TEXT, mahalle_norm TEXT, ada_norm TEXT, parsel_norm TEXT,
    props_json TEXT, geometry_json TEXT NOT NULL      -- geometri KAYNAK CRS'inde saklanır
);
CREATE INDEX IF NOT EXISTS idx_parcels_lookup ON parcels(ada_norm, parsel_norm, mahalle_norm);
CREATE INDEX IF NOT EXISTS idx_parcels_dataset ON parcels(dataset_id);
"""

# listings tablosuna eklenecek sütunlar: yalnızca eksikse ALTER TABLE ADD COLUMN (veri kaybı yok)
LISTING_NEW_COLUMNS = {
    "province": "TEXT", "district": "TEXT", "property_type": "TEXT", "listed_by": "TEXT",
    "site": "TEXT", "approved_at": "TEXT",
}


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _columns(con, table: str) -> set[str]:
    return {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}


def init_db():
    with connect() as con:
        con.executescript(SCHEMA)  # IF NOT EXISTS: mevcut veriyi bozmaz
        existing = _columns(con, "listings")
        for col, typ in LISTING_NEW_COLUMNS.items():
            if col not in existing:  # kimlik değerleri sabit sözlükten gelir, kullanıcı girdisi değil
                con.execute(f"ALTER TABLE listings ADD COLUMN {col} {typ}")
        # DB Browser için okunabilir görünüm: id = SQLite satır kimliği, listing_no = Emlakjet ilan numarası
        con.execute("DROP VIEW IF EXISTS v_listings_overview")
        con.execute("""CREATE VIEW v_listings_overview AS
            SELECT l.id AS row_id, l.listing_no AS emlakjet_ilan_no, l.listing_url, l.province, l.district,
                   l.neighborhood, c.ada, c.parsel, c.latitude, c.longitude, l.created_at
            FROM listings l LEFT JOIN cadastral_records c ON c.listing_id = l.id""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_listings_url ON listings(listing_url)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_listings_no ON listings(listing_no)")
        # Başka bir uygulamanın (Land Data Collector) sürüm numarasını ezmemek için yalnızca 0 ise yaz
        if con.execute("PRAGMA user_version").fetchone()[0] == 0:
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
