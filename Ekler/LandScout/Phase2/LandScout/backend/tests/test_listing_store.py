import pytest

from app.schemas import RawField, SaveCadastral, SaveListingRequest
from app.services import listing_store as ls


def req(**kw):
    base = dict(approved=True, site="emlakjet", page_url="https://www.emlakjet.com/ilan/x-123456/?utm=1",
                fields={"ilan_no": RawField(raw="123456"), "price_tl": RawField(raw="1.000.000"),
                        "area_m2": RawField(raw="500"), "neighborhood": RawField(raw="Yunus Emre Mah."),
                        "ada": RawField(raw="12", user_edited=True), "parsel": RawField(raw="3", user_edited=True),
                        "kaks": RawField(raw="0,30")})
    base.update(kw)
    return SaveListingRequest(**base)


def test_migration_preserves_phase1_data(tmp_path, monkeypatch):
    import sqlite3
    from app import database
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    con.executescript("""CREATE TABLE listings (id INTEGER PRIMARY KEY AUTOINCREMENT, listing_no TEXT, listing_date TEXT,
      listing_url TEXT, neighborhood TEXT, zoning_status TEXT, area_m2 REAL, price_tl REAL, unit_tl_m2 REAL, emsal TEXT,
      gabari TEXT, title_deed TEXT, source_type TEXT, latitude REAL, longitude REAL, coordinate_source TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP); INSERT INTO listings (listing_no) VALUES ('OLD1');""")
    con.commit(); con.close()
    monkeypatch.setattr(database, "DB_PATH", p)
    database.init_db(); database.init_db()  # tekrar çalıştırmak güvenli
    with database.connect() as c:
        assert c.execute("SELECT listing_no FROM listings").fetchone()[0] == "OLD1"
        assert {"province", "district", "property_type", "listed_by"} <= {r[1] for r in c.execute("PRAGMA table_info(listings)")}


def test_requires_approval(db):
    with pytest.raises(ls.SaveError) as e:
        ls.save_listing(req(approved=False))
    assert e.value.code == "NOT_APPROVED"
    assert ls.list_listings()["total"] == 0


def test_save_get_and_duplicate(db):
    cad = SaveCadastral(latitude=41.0, longitude=29.0, geometry_source="User-provided GeoJSON",
                        resolution_status="RESOLVED", location_kind="parcel_centroid", crs="EPSG:5254",
                        geometry={"type": "Polygon", "coordinates": [[[29, 41], [29.1, 41], [29.1, 41.1], [29, 41]]]})
    r = ls.save_listing(req(cadastral=cad))
    got = ls.get_listing(r["id"])
    L = got["listing"]
    assert L["unit_tl_m2"] == 2000 and L["emsal"] == "0.3" and L["listing_url"] == "https://www.emlakjet.com/ilan/x-123456"
    assert got["cadastral"][0]["ada"] == "12" and got["cadastral"][0]["geometry"]["type"] == "Polygon"
    statuses = {v["field_name"]: v["status"] for v in got["validations"]}
    assert statuses["ada"] == "VERIFIED" and statuses["price_tl"] == "EXTRACTED" and statuses["coordinates"] == "VERIFIED"
    with pytest.raises(ls.SaveError) as e:
        ls.save_listing(req())
    assert e.value.status_code == 409 and e.value.code == "DUPLICATE"
    assert ls.save_listing(req(allow_duplicate=True))["id"] != r["id"]
    assert ls.list_listings(q="123456")["total"] == 2


def test_possible_duplicate_same_parcel(db):
    ls.save_listing(req())
    r = ls.save_listing(req(page_url="https://www.emlakjet.com/ilan/other-999999",
                            fields={**req().fields, "ilan_no": RawField(raw="999999")}))
    assert any(d["certainty"] == "possible" for d in r["duplicates"])


def test_invalid_geometry_rejected(db):
    with pytest.raises(ls.SaveError):
        ls.save_listing(req(cadastral=SaveCadastral(geometry={"type": "LineString", "coordinates": []})))
