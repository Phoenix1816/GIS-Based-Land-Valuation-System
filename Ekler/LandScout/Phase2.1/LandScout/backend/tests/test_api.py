"""API testleri: fastapi + httpx kuruluysa çalışır."""
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient


@pytest.fixture()
def client(db):
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8000") as c:
        yield c


def test_health_preserves_phase1_keys(client):
    d = client.get("/api/health").json()
    assert d["status"] == "ok" and {"version", "db_path", "listing_count"} <= d.keys()


def test_security_guards(client):
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/api/listings/validate", json={"fields": {}}, headers={"Origin": "https://evil.example"}).status_code == 403
    ok_origin = "chrome-extension://" + "a" * 32
    assert client.post("/api/listings/validate", json={"fields": {}}, headers={"Origin": ok_origin}).status_code == 200
    pre = client.options("/api/listings", headers={"Origin": ok_origin, "Access-Control-Request-Method": "POST"})
    assert pre.headers.get("access-control-allow-origin") == ok_origin


def test_analyze_validate_save_flow(client):
    body = {"site": "emlakjet", "page_url": "https://www.emlakjet.com/ilan/x-123456",
            "fields": {"ilan_no": {"raw": "123456"}, "price_tl": {"raw": "1.000.000 TL"}, "area_m2": {"raw": "500 m²"}},
            "description": "12 ada 3 parsel. 0532 111 22 33"}
    a = client.post("/api/listings/analyze", json=body).json()
    assert a["fields"]["unit_tl_m2"]["value"] == 2000 and a["fields"]["ada"]["value"] == "12"
    assert "0532" not in json.dumps(a)
    save = {"approved": False, "site": "emlakjet", "page_url": body["page_url"], "fields": {
        k: {"raw": str(v["value"]), "source": v["source"]} for k, v in a["fields"].items() if v["value"] is not None and k != "unit_tl_m2"}}
    r = client.post("/api/listings", json=save)
    assert r.status_code == 422 and r.json()["error"]["code"] == "NOT_APPROVED"
    save["approved"] = True
    r = client.post("/api/listings", json=save)
    assert r.status_code == 201
    lid = r.json()["id"]
    assert client.post("/api/listings", json=save).status_code == 409
    assert client.get(f"/api/listings/{lid}").json()["listing"]["unit_tl_m2"] == 2000
    assert client.get("/api/listings/9999").status_code == 404
    assert client.get("/api/listings").json()["total"] == 1
    assert client.post("/api/listings/analyze", json={"site": "x"}).json()["error"]["code"] == "VALIDATION_ERROR"


def test_resolve_manual_and_validation(client):
    r = client.post("/api/parcels/resolve", json={"manual": {"latitude": 41, "longitude": 29}}).json()
    assert r["status"] == "MANUAL"
    assert client.post("/api/parcels/resolve", json={"manual": {"latitude": 95, "longitude": 29}}).status_code == 422


def test_import_endpoints(client):
    pytest.importorskip("shapely"); pytest.importorskip("pyproj")
    sq = [[29.0, 41.0], [29.001, 41.0], [29.001, 41.001], [29.0, 41.001], [29.0, 41.0]]
    gj = json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [sq]},
                     "properties": {"adaNo": 5, "parselNo": 6, "mahalle": "Orta"}}]})
    assert client.post("/api/parcels/import-geojson", files={"file": ("a.txt", gj)}).status_code == 415
    assert client.post("/api/parcels/import-geojson", files={"file": ("a.geojson", b"")}).status_code == 422
    r = client.post("/api/parcels/import-geojson", files={"file": ("a.geojson", gj)})
    assert r.status_code == 201 and r.json()["feature_count"] == 1
    res = client.post("/api/parcels/resolve", json={"neighborhood": "Orta", "ada": "5", "parsel": "6"}).json()
    assert res["status"] == "RESOLVED"
    assert client.get(f"/api/parcels/{res['parcel_id']}").json()["geometry"]["type"] == "Polygon"
    ds = client.get("/api/parcels/datasets").json()["items"]
    assert client.delete(f"/api/parcels/datasets/{ds[0]['id']}").status_code == 200
    assert client.delete("/api/parcels/datasets/999").status_code == 404
