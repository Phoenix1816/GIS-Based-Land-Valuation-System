"""Emlakjet adaptörünü GERÇEK Chromium'da SENTETİK bir sayfa üzerinde sınar.
Bu test gerçek emlakjet.com DOM'unu doğrulamaz (site otomatik erişimi reddetti)."""
import json
import pathlib

import pytest

pw = pytest.importorskip("playwright.sync_api")

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTENT = ROOT / "extension-chrome" / "content"
FIXTURE = (pathlib.Path(__file__).parent / "fixtures" / "emlakjet_synthetic.html").read_text(encoding="utf-8")
FILES = ["base-adapter.js", "emlakjet.js", "sahibinden.js", "hepsiemlak.js", "analyze.js"]


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def run(browser, url, html=FIXTURE):
    page = browser.new_page()
    page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html))
    page.goto(url)
    for f in FILES:
        page.add_script_tag(path=str(CONTENT / f))
    res = page.evaluate("() => __LandScout.analyze()")
    page.close()
    return res


def test_emlakjet_extraction(browser):
    r = run(browser, "https://www.emlakjet.com/ilan/ornek-arsa-20138827?utm=x")
    assert r["ok"] and r["site"] == "emlakjet"
    assert r["page_url"] == "https://www.emlakjet.com/ilan/ornek-arsa-20138827"   # sorgu parametresi atılır
    f = r["fields"]
    assert f["ilan_no"]["raw"] == "20138827"
    assert f["listing_date"]["raw"] == "12 Aralık 2025"
    assert f["zoning_status"]["raw"] == "Konut"
    assert f["area_m2"]["raw"] == "1.250 m²"
    assert f["kaks"]["raw"] == "0,30"
    assert f["gabari"]["raw"] == "Belirtilmemiş"
    assert f["title_deed"]["raw"] == "Hisseli Tapu"
    assert f["listed_by"]["raw"] == "Emlak Ofisinden"
    assert f["pafta"]["raw"] == "N23-a-04-b"
    # fiyat: JSON-LD öncelikli (benzer ilan fiyatı karışmamalı)
    assert f["price_tl"]["raw"].startswith("11000000")
    # konum: breadcrumb (mahalle kesin, il/ilçe zayıf)
    assert f["neighborhood"]["raw"] == "Yunus Emre Mahallesi" and not f["neighborhood"].get("weak")
    assert f["district"]["raw"] == "Sancaktepe" and f["district"]["weak"]
    assert f["province"]["raw"] == "İstanbul" and f["province"]["weak"]


def test_no_personal_data(browser):
    r = run(browser, "https://www.emlakjet.com/ilan/ornek-arsa-20138827")
    blob = json.dumps(r, ensure_ascii=False)
    for secret in ("Ahmet", "Örnekoğlu", "0532", "123 45 67", "satici@ornek.com"):
        assert secret not in blob, secret
    assert "[telefon]" in r["description"] and "[e-posta]" in r["description"]
    assert "1234 ada 56 parsel" in r["description"]


def test_not_a_listing_page(browser):
    r = run(browser, "https://www.emlakjet.com/satilik-arsa/istanbul")
    assert not r["ok"] and r["error"] == "NOT_A_LISTING_PAGE"


def test_unsupported_and_placeholder_sites(browser):
    assert run(browser, "https://example.org/ilan/1")["error"] == "UNSUPPORTED_SITE"
    assert run(browser, "https://www.sahibinden.com/ilan/1")["error"] == "ADAPTER_NOT_IMPLEMENTED"
    assert run(browser, "https://www.hepsiemlak.com/x-ilan-1")["error"] == "ADAPTER_NOT_IMPLEMENTED"


def test_missing_fields_are_absent_not_invented(browser):
    html = "<html><head><title>x</title></head><body><main><h1>Boş</h1></main></body></html>"
    r = run(browser, "https://www.emlakjet.com/ilan/bos-ilan-1", html)
    assert r["ok"]
    assert "ilan_no" not in r["fields"] or r["fields"]["ilan_no"]["raw"] != "1"  # URL'de 5+ hane yoksa uydurulmaz
    for k in ("price_tl", "area_m2", "ada", "parsel", "zoning_status"):
        assert k not in r["fields"]
    assert r["description"] == ""
