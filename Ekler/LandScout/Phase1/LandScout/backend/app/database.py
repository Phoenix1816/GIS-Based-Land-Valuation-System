import os, sqlite3
from pathlib import Path

# Varsayılan: <LandScout>/data/listings.db ; gerçek DB için LDC_DB_PATH ortam değişkeni
DB_PATH = Path(os.environ.get("LDC_DB_PATH", Path(__file__).resolve().parents[2] / "data" / "listings.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_no TEXT, listing_date TEXT, listing_url TEXT, neighborhood TEXT,
    zoning_status TEXT, area_m2 REAL, price_tl REAL, unit_tl_m2 REAL,
    emsal TEXT, gabari TEXT, title_deed TEXT, source_type TEXT,
    latitude REAL, longitude REAL, coordinate_source TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect() as con:
        con.executescript(SCHEMA)  # IF NOT EXISTS: mevcut veriyi bozmaz
