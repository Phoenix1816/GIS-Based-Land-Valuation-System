"""Yan paneli gerçek Chromium'da çalıştırır. Backend, FastAPI KATMANI OLMADAN gerçek servis fonksiyonlarını saran
bir stdlib HTTP sunucusudur; /api/parcels/resolve ise SABİT (sahte) bir yanıt döner. Amaç: panel JS akışını
(analiz -> düzenleme -> doğrulama -> çözümleme -> onay -> kayıt) ve çalışma zamanı hatalarını yakalamak."""
import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_adapter import FIXTURE, run  # noqa: E402

CANNED = {"status": "RESOLVED", "location_kind": "parcel_centroid", "latitude": 41.0005, "longitude": 29.0005,
          "geometry": {"type": "Polygon", "coordinates": [[[29, 41], [29.001, 41], [29.001, 41.001], [29, 41.001], [29, 41]]]},
          "geometry_type": "Polygon", "source_crs": "EPSG:5254", "display_crs": "EPSG:4326", "parcel_area_m2": 9340.1,
          "attribute_area_m2": 1300.5, "data_source": "User-provided GeoJSON", "dataset": "demo", "parcel_id": 1,
          "warnings": [{"code": "PRECISION", "message": "Koordinat parsel merkezidir."}], "candidates": [],
          "verified_fields": {"ada": {"value": "1234", "source": "User-provided GeoJSON", "note": "demo"},
                              "parsel": {"value": "56", "source": "User-provided GeoJSON", "note": "demo"}},
          "dataset_fields": {}, "precision_note": "x", "message": None}


@pytest.fixture()
def server(tmp_path, monkeypatch):
    from app import database
    from app.schemas import AnalyzeRequest, SaveListingRequest, ValidateRequest
    from app.services import listing_store
    from app.services.validation import build_analysis
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "smoke.db")
    database.init_db()
    ext = ROOT / "extension-chrome"

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code); self.send_header("Content-Type", ctype)
            self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Access-Control-Allow-Headers", "*")
            self.send_header("Access-Control-Allow-Methods", "*"); self.end_headers(); self.wfile.write(data)
        def do_OPTIONS(self): self._send(204, b"")
        def do_GET(self):
            if self.path.startswith("/api/health"):
                return self._send(200, {"status": "ok", "version": "t", "db_path": "x", "listing_count": 0, "dataset_count": 0,
                                        "parcel_count": 0, "schema_version": 2, "gis": {"shapely": "1", "pyproj": "1", "geopandas": "1"}})
            if self.path.startswith("/api/parcels/datasets"): return self._send(200, {"items": []})
            f = ext / self.path.lstrip("/")
            if f.is_file():
                return self._send(200, f.read_bytes(), {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".png": "image/png"}.get(f.suffix, "text/plain"))
            self._send(404, {})
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if self.path == "/api/listings/analyze":
                    r = AnalyzeRequest(**body); out = build_analysis(r.site, r.page_url, r.fields, r.description)
                elif self.path == "/api/listings/validate":
                    r = ValidateRequest(**body); out = build_analysis(r.site, r.page_url, r.fields, r.description)
                elif self.path == "/api/listings":
                    try: return self._send(201, listing_store.save_listing(SaveListingRequest(**body)))
                    except listing_store.SaveError as e:
                        return self._send(e.status_code, {"error": {"code": e.code, "message": e.message, "details": e.details}})
                elif self.path == "/api/parcels/resolve": return self._send(200, CANNED)
                else: return self._send(404, {})
                self._send(200, json.loads(out.model_dump_json()))
            except Exception as e:  # pragma: no cover
                self._send(500, {"error": {"code": "TEST", "message": repr(e)}})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1], database
    srv.shutdown()


CHROME_MOCK = """
window.__RESULT = %s;
const store = {};
window.chrome = { storage: { local: { get: async () => ({}), set: async () => {} } },
  tabs: { query: async () => [{ id: 1 }], onUpdated: { addListener() {} }, onActivated: { addListener() {} } },
  scripting: { executeScript: async (o) => o.func ? [{ result: window.__RESULT }] : [] } };
"""


def test_full_panel_flow(server):
    port, database = server
    with sync_playwright() as p:
        b = p.chromium.launch()
        analysis = run(b, "https://www.emlakjet.com/ilan/ornek-arsa-20138827")
        page = b.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.add_init_script(CHROME_MOCK % json.dumps(analysis))
        page.goto(f"http://127.0.0.1:{port}/sidepanel/sidepanel.html")
        page.fill("#backendUrl", f"http://127.0.0.1:{port}")
        page.click("#checkBtn"); page.wait_for_selector("#badge.ok")

        page.click("#analyzeBtn")
        page.wait_for_function("document.getElementById('f_ada') && document.getElementById('f_ada').value === '1234'")
        assert page.input_value("#f_parsel") == "56"
        assert page.input_value("#f_unit_tl_m2") == "8800"                    # 11.000.000 / 1.250
        assert page.input_value("#f_neighborhood") == "Yunus Emre Mahallesi"
        assert page.input_value("#f_kaks") == "0.3"
        page_text = page.inner_text("body")
        assert "Hisseli" in page_text and "DEĞİLDİR" in page_text           # hisse uyarısı
        assert page.is_checked("#sharedChk")
        assert "Ahmet" not in page_text and "0532" not in page_text
        assert page.is_disabled("#saveBtn")                                   # onay olmadan kayıt yok

        page.fill("#f_gabari", "7.50"); page.press("#f_gabari", "Tab")
        page.wait_for_function("document.querySelector('#validationBody').innerText.includes('Kullanıcı girdisi')")

        page.click("#resolveBtn"); page.wait_for_selector("#geoInfo dd")
        assert "41.0005000" in page.inner_text("#geoInfo") and "EPSG:4326" in page.inner_text("#geoInfo")
        assert page.is_visible("#mapSvg path") and page.is_enabled("#copyCoordBtn")

        page.check("#approveChk"); assert page.is_enabled("#saveBtn")
        with database.connect() as con:
            assert con.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 0  # henüz kaydedilmedi
        page.click("#saveBtn"); page.wait_for_selector("#saveMsg:not([hidden])")
        assert "Kaydedildi" in page.inner_text("#saveMsg")
        with database.connect() as con:
            row = con.execute("SELECT * FROM listings").fetchone()
            assert row["listing_no"] == "20138827" and row["unit_tl_m2"] == 8800 and row["gabari"] == "7.50"
            assert row["latitude"] == 41.0005 and row["listed_by"] == "Emlak Ofisinden"
            assert con.execute("SELECT COUNT(*) FROM field_validations").fetchone()[0] > 15
        # aynı ilanı tekrar kaydetmek mükerrer olarak reddedilir
        page.check("#approveChk"); page.click("#saveBtn")
        page.wait_for_function("document.getElementById('saveMsg').innerText.includes('zaten kayıtlı')")
        assert page.is_visible("#saveDupBtn")
        b.close()
    # beklenen ağ hataları: varsayılan 8000'e ilk deneme (reddedildi) ve mükerrer kayıt 409'u
    assert [e for e in errors if "Failed to load resource" not in e] == []
