"""GIS testleri: shapely/pyproj (ve shapefile için geopandas) kuruluysa çalışır, değilse atlanır."""
import io
import json
import zipfile

import pytest

pytest.importorskip("shapely")
pytest.importorskip("pyproj")

from app.schemas import ResolveRequest
from app.services import geometry as geo
from app.services import parcel_store as ps

SQ = [[29.000, 41.000], [29.001, 41.000], [29.001, 41.001], [29.000, 41.001], [29.000, 41.000]]  # boylam, enlem


def fc(feats, crs=None):
    d = {"type": "FeatureCollection", "features": feats}
    if crs:
        d["crs"] = {"type": "name", "properties": {"name": crs}}
    return json.dumps(d).encode()


def feat(ada, parsel, mahalle="Yunus Emre", ring=SQ, **extra):
    return {"type": "Feature", "properties": {"ada_no": ada, "parsel_no": parsel, "mahalle_adi": mahalle, **extra},
            "geometry": {"type": "Polygon", "coordinates": [ring]}}


def load(data, **kw):
    feats, declared, skipped = geo.read_geojson(data)
    return ps.import_features(name="t", kind="geojson", filename="t.geojson", features=feats, declared_crs=declared,
                              crs_override=kw.get("crs"), mapping=kw.get("mapping"), skipped=skipped)


def test_field_alias_detection():
    m = geo.detect_field_mapping(["adaNo", "PARSEL_NO", "Mahalle_Adi", "PAFTA", "TAPU_ALANI", "il_adi", "ilce"])
    assert (m["ada"], m["parsel"], m["mahalle"], m["pafta"], m["alan"], m["il"], m["ilce"]) == (
        "adaNo", "PARSEL_NO", "Mahalle_Adi", "PAFTA", "TAPU_ALANI", "il_adi", "ilce")


def test_wgs84_geojson_area_centroid_order(db):
    load(fc([feat(12, 3, TAPU_ALANI="9.340,5")]))
    r = ps.resolve(ResolveRequest(neighborhood="YUNUS EMRE MAH.", ada="12", parsel="3"))
    assert r["status"] == "RESOLVED" and r["location_kind"] == "parcel_centroid"
    assert r["latitude"] == pytest.approx(41.0005, abs=1e-5) and r["longitude"] == pytest.approx(29.0005, abs=1e-5)
    assert r["parcel_area_m2"] == pytest.approx(9340, rel=0.02)          # ~111,2 m x ~84 m
    assert r["display_crs"] == "EPSG:4326" and r["geometry_type"] == "Polygon"
    assert r["geometry"]["coordinates"][0][0] == [29.0, 41.0]            # [boylam, enlem]
    assert any(w["code"] == "PRECISION" for w in r["warnings"])
    assert r["verified_fields"]["ada"]["source"] == "User-provided GeoJSON"


def test_projected_crs_roundtrip(db):
    from pyproj import Transformer
    t = Transformer.from_crs("EPSG:4326", "EPSG:5254", always_xy=True)
    ring = [list(t.transform(x, y)) for x, y in SQ]
    load(fc([feat(1, 1, ring=ring)], crs="urn:ogc:def:crs:EPSG::5254"))
    r = ps.resolve(ResolveRequest(ada="1", parsel="1", neighborhood="yunus emre"))
    assert r["status"] == "RESOLVED" and r["source_crs"] == "EPSG:5254"
    assert r["latitude"] == pytest.approx(41.0005, abs=2e-5) and r["longitude"] == pytest.approx(29.0005, abs=2e-5)


def test_needs_crs_and_mismatch(db):
    big = [[500000, 4540000], [500100, 4540000], [500100, 4540100], [500000, 4540100], [500000, 4540000]]
    with pytest.raises(geo.GISError) as e:
        load(fc([feat(1, 1, ring=big)]))
    assert e.value.code == "NEEDS_CRS"
    # yanlış CRS: TM koordinatları 3857 sanılırsa Türkiye dışına düşer -> reddedilir (sessizce yanlış konum yok)
    with pytest.raises(geo.GISError) as e:
        load(fc([feat(1, 1, ring=big)]), crs="EPSG:3857")
    assert e.value.code == "CRS_MISMATCH"


def test_field_mapping_flow(db):
    data = fc([{"type": "Feature", "properties": {"X1": 5, "X2": 6}, "geometry": {"type": "Polygon", "coordinates": [SQ]}}])
    with pytest.raises(geo.GISError) as e:
        load(data)
    assert e.value.code == "NEEDS_FIELD_MAPPING" and e.value.details["fields"] == ["X1", "X2"]
    out = load(data, mapping={"ada": "X1", "parsel": "X2"})
    assert out["feature_count"] == 1 and any("mahalle" in w for w in out["warnings"])
    assert ps.resolve(ResolveRequest(ada="5", parsel="6"))["status"] == "RESOLVED"


def test_statuses(db):
    assert ps.resolve(ResolveRequest(ada="1", parsel="1"))["status"] == "NO_DATASET"
    load(fc([feat(1, 1, "A Mah"), feat(1, 1, "B Mah"), feat(2, 2, "A Mah")]))
    assert ps.resolve(ResolveRequest(ada="1", parsel="1"))["status"] == "AMBIGUOUS"
    assert ps.resolve(ResolveRequest(ada="1", parsel="1", neighborhood="B"))["status"] == "RESOLVED"
    r = ps.resolve(ResolveRequest(ada="2", parsel="2", neighborhood="Z"))
    assert r["status"] == "NOT_FOUND" and r["candidates"]      # yanlış mahalleye otomatik eşleşmez
    assert ps.resolve(ResolveRequest(ada="9", parsel="9"))["status"] == "NOT_FOUND"
    assert ps.resolve(ResolveRequest(ada="1"))["status"] == "INSUFFICIENT_INPUT"
    pick = ps.resolve(ResolveRequest(ada="1", parsel="1"))["candidates"][0]["parcel_id"]
    assert ps.resolve(ResolveRequest(parcel_id=pick))["status"] == "RESOLVED"


def test_shared_and_area_warnings(db):
    load(fc([feat(1, 1, TAPU_ALANI=9340)]))
    r = ps.resolve(ResolveRequest(ada="1", parsel="1", shared_ownership=True, listing_area_m2=500))
    codes = {w["code"] for w in r["warnings"]}
    assert {"SHARED_OWNERSHIP_LOCATION", "LISTING_AREA_DIFFERS"} <= codes


def test_manual_fallback(db):
    r = ps.resolve(ResolveRequest(manual={"latitude": 41.0, "longitude": 29.0}))
    assert r["status"] == "MANUAL" and r["location_kind"] == "manual" and r["geometry"] is None
    r = ps.resolve(ResolveRequest(manual={"latitude": 29.0, "longitude": 41.0}))      # ters sıra: Türkiye dışı uyarısı
    assert any(w["code"] == "OUTSIDE_TURKEY" for w in r["warnings"])


def test_invalid_geometry_repaired(db):
    bow = [[29, 41], [29.001, 41.001], [29.001, 41], [29, 41.001], [29, 41]]          # kelebek (self-intersection)
    load(fc([feat(1, 1, ring=bow)]))
    r = ps.resolve(ResolveRequest(ada="1", parsel="1"))
    assert r["status"] == "RESOLVED" and any(w["code"] == "GEOMETRY_REPAIRED" for w in r["warnings"])


def test_bad_geojson():
    for bad in (b"not json", b'{"foo":1}', b'{"type":"FeatureCollection","features":[]}'):
        with pytest.raises(geo.GISError):
            geo.read_geojson(bad)


def test_zip_safety():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.shp", b"x")
    with pytest.raises(geo.GISError) as e:
        geo.list_shapefiles_in_zip(buf.getvalue())
    assert e.value.code == "ZIP_UNSAFE_PATH"
    with pytest.raises(geo.GISError):
        geo.list_shapefiles_in_zip(b"not a zip")


def test_shapefile_zip(db, tmp_path):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Polygon
    gdf = gpd.GeoDataFrame({"ADA_NO": [7], "PARSEL_NO": [8], "MAHALLE_AD": ["Çiçek Mah"]}, geometry=[Polygon(SQ)], crs="EPSG:4326")
    d = tmp_path / "s"; d.mkdir()
    gdf.to_file(d / "parsel.shp", encoding="utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in d.iterdir():
            z.write(p, p.name)
    feats, declared, skipped, info = geo.read_shapefile_zip(buf.getvalue())
    out = ps.import_features(name="shp", kind="shapefile", filename="s.zip", features=feats, declared_crs=declared,
                             crs_override=None, mapping=None, skipped=skipped)
    assert out["feature_count"] == 1
    assert ps.resolve(ResolveRequest(neighborhood="ÇİÇEK", ada="7", parsel="8"))["status"] == "RESOLVED"
