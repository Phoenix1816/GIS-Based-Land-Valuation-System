"""Kullanıcı sağlı parsel veri setleri (GeoJSON / Shapefile) ve parsel çözümleme.

Veri setleri yalnızca yerel SQLite dosyasında tutulur; hiçbir yere gönderilmez.
Çözümleme sırası: kullanıcı verisi (yerel veri setleri) -> elle koordinat (yedek).
Resmî bir dış kadastro servisi UYDURULMAZ; entegre edilmemiştir (bkz. docs/LIMITATIONS).
"""
from __future__ import annotations

import json
from typing import Any, Optional

from .. import database
from ..schemas import (ResolveRequest, SRC_GEOJSON, SRC_MANUAL, SRC_SHAPEFILE)
from . import geometry as geo
from .geometry import GISError
from .textnorm import NumberParseError, fold, norm_parcel_no, norm_place, parse_tr_number

PRECISION_NOTE = ("Koordinat, eşleşen parselin ağırlık merkezidir. İlan haritası konumu veya ölçülmüş/ayrı tapulu "
                  "mülk konumu DEĞİLDİR; kaynak verinin sağladığından daha yüksek hassasiyet iddia edilmez.")
AREA_TOLERANCE = 0.05


def _to_float(v) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        x, _ = parse_tr_number(v)
        return x
    except NumberParseError:
        return None


def _str(v) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


# ------------------------------------------------------------------ içe aktarma
def import_features(*, name: str, kind: str, filename: Optional[str], features: list[dict],
                    declared_crs: Optional[str], crs_override: Optional[str], mapping: Optional[dict],
                    skipped: int) -> dict:
    """Okunmuş özellikleri alan eşlemesi ve CRS doğrulamasıyla veritabanına yazar."""
    geo._need("shapely", "pyproj")
    names = geo.collect_property_names(features)
    detected = geo.detect_field_mapping(names)
    final = dict(detected)
    for k, v in (mapping or {}).items():          # kullanıcı eşlemesi otomatik tespiti ezer
        if k not in geo.FIELD_ALIASES:
            raise GISError("INVALID_MAPPING", f"Bilinmeyen eşleme alanı: {k!r}")
        if v:
            if v not in names:
                raise GISError("INVALID_MAPPING", f"Dosyada {v!r} adlı alan yok.", {"fields": names})
            final[k] = v
    missing = [k for k in geo.REQUIRED_MAPPING if not final.get(k)]
    if missing:
        raise GISError("NEEDS_FIELD_MAPPING",
                       "Ada/parsel alanları otomatik bulunamadı; alan eşlemesini seçin.",
                       {"missing": missing, "fields": names, "detected": detected,
                        "samples": geo.sample_values(features, names)})

    crs, crs_label, crs_origin = geo.detect_crs([f["geometry"] for f in features], declared_crs, crs_override)
    extent = geo.check_dataset_extent([f["geometry"] for f in features], crs)
    warnings = []
    if not final.get("mahalle"):
        warnings.append("Veri setinde mahalle alanı yok: eşleştirme yalnızca ada/parsel ile yapılır, "
                        "aynı ada/parsel birden fazla mahallede varsa sonuç belirsiz (AMBIGUOUS) olur.")
    if crs_origin == "assumed-geographic":
        warnings.append("CRS dosyada belirtilmemişti; koordinatlar derece aralığında olduğundan EPSG:4326 (boylam, enlem) varsayıldı.")

    label = SRC_GEOJSON if kind == "geojson" else SRC_SHAPEFILE
    rows = []
    for f in features:
        p = f["properties"]
        g = lambda k: p.get(final[k]) if final.get(k) else None  # noqa: E731
        mah, ada, par = _str(g("mahalle")), g("ada"), g("parsel")
        rows.append((
            _str(g("il")), _str(g("ilce")), mah, _str(ada), _str(par), _str(g("pafta")), _to_float(g("alan")),
            norm_place(_str(g("il"))), norm_place(_str(g("ilce"))), norm_place(mah),
            norm_parcel_no(ada), norm_parcel_no(par),
            json.dumps(p, ensure_ascii=False, default=str), json.dumps(f["geometry"], separators=(",", ":")),
        ))
    with database.connect() as con:
        cur = con.execute(
            "INSERT INTO parcel_datasets (name, kind, filename, source_label, crs, feature_count, skipped_count, "
            "field_mapping) VALUES (?,?,?,?,?,?,?,?)",
            (name, kind, filename, label, crs_label, len(rows), skipped, json.dumps(final)))
        ds_id = cur.lastrowid
        con.executemany(
            "INSERT INTO parcels (dataset_id, il, ilce, mahalle, ada, parsel, pafta, area_attr, il_norm, ilce_norm, "
            "mahalle_norm, ada_norm, parsel_norm, props_json, geometry_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [(ds_id, *r) for r in rows])
        con.commit()
    return {"dataset_id": ds_id, "name": name, "kind": kind, "source": label, "crs": crs_label,
            "crs_origin": crs_origin, "feature_count": len(rows), "skipped_non_polygon": skipped,
            "field_mapping": final, "bounds_epsg4326": extent, "warnings": warnings}


def list_datasets() -> list[dict]:
    with database.connect() as con:
        return [dict(r) for r in con.execute(
            "SELECT id, name, kind, filename, source_label, crs, feature_count, skipped_count, field_mapping, "
            "created_at FROM parcel_datasets ORDER BY id DESC")]


def delete_dataset(ds_id: int) -> bool:
    with database.connect() as con:
        cur = con.execute("DELETE FROM parcel_datasets WHERE id = ?", (ds_id,))
        con.commit()
        return cur.rowcount > 0


# ------------------------------------------------------------------ çözümleme
def _parcel_row(con, parcel_id: int):
    return con.execute("""SELECT p.*, d.name AS ds_name, d.source_label, d.crs AS ds_crs
                          FROM parcels p JOIN parcel_datasets d ON d.id = p.dataset_id WHERE p.id = ?""",
                       (parcel_id,)).fetchone()


def _summary(r) -> dict:
    return {"parcel_id": r["id"], "dataset": r["ds_name"], "il": r["il"], "ilce": r["ilce"], "mahalle": r["mahalle"],
            "ada": r["ada"], "parsel": r["parsel"], "pafta": r["pafta"]}


def _geometry_result(r, req: ResolveRequest, status_note: Optional[str] = None) -> dict:
    crs = geo.parse_crs(r["ds_crs"])
    try:
        info = geo.analyze_geometry(json.loads(r["geometry_json"]), crs)
    except GISError as e:
        return {"status": "INVALID_GEOMETRY", "location_kind": None, "message": e.message, "warnings": [],
                "candidates": [_summary(r)], "parcel_id": r["id"]}
    warnings: list[dict] = [{"code": "PRECISION", "message": PRECISION_NOTE}]
    if info["was_repaired"]:
        warnings.append({"code": "GEOMETRY_REPAIRED",
                         "message": f"Kaynak geometri geçersizdi ({info['validity_note']}); alan/merkez onarılmış geometriden hesaplandı."})
    if not info["centroid_inside"]:
        warnings.append({"code": "CENTROID_OUTSIDE",
                         "message": "Ağırlık merkezi parsel dışında kaldı; parsel içindeki temsilî nokta kullanıldı."})
    if not geo.in_turkey(info["latitude"], info["longitude"]):
        warnings.append({"code": "OUTSIDE_TURKEY",
                         "message": "Hesaplanan koordinat Türkiye sınırları dışında; CRS veya eksen sırası hatalı olabilir."})
    attr_area = r["area_attr"]
    area = info["area_m2"]
    if attr_area and abs(attr_area - area) / max(attr_area, 1e-9) > AREA_TOLERANCE:
        warnings.append({"code": "ATTR_AREA_MISMATCH",
                         "message": f"Veri setindeki alan özniteliği ({attr_area:g} m²) ile geometriden hesaplanan alan "
                                    f"({area:g} m²) %5'ten fazla farklı. Tapu alanı ile geometrik alan aynı olmayabilir."})
    ref_area = attr_area or area
    if req.listing_area_m2 and abs(req.listing_area_m2 - ref_area) / ref_area > AREA_TOLERANCE:
        warnings.append({"code": "LISTING_AREA_DIFFERS",
                         "message": f"İlan alanı ({req.listing_area_m2:g} m²) parsel alanından ({ref_area:g} m²) farklı: "
                                    f"hisseli/bölünmüş satış olabilir. İlan alanı ≠ parsel alanı ≠ ana parsel alanı."})
    if req.shared_ownership:
        warnings.append({"code": "SHARED_OWNERSHIP_LOCATION",
                         "message": "Hisseli/paylı tapu: ana parselin ağırlık merkezi, hissenin gerçek konumu DEĞİLDİR."})
    if req.pafta and r["pafta"] and fold(req.pafta) != fold(r["pafta"]):
        warnings.append({"code": "PAFTA_MISMATCH",
                         "message": f"İlandaki pafta ({req.pafta}) ile veri setindeki pafta ({r['pafta']}) farklı."})
    verified = {k: {"value": v, "source": r["source_label"],
                    "note": f"“{r['ds_name']}” veri setinde eşleşti"} for k, v in
                (("ada", norm_parcel_no(r["ada"])), ("parsel", norm_parcel_no(r["parsel"]))) if v is not None}
    dataset_fields = {}
    if r["pafta"]:
        dataset_fields["pafta"] = {"value": r["pafta"], "source": r["source_label"], "note": f"“{r['ds_name']}”"}
    if attr_area:
        dataset_fields["parcel_area_m2"] = {"value": attr_area, "source": r["source_label"],
                                            "note": f"“{r['ds_name']}” alan özniteliği (tapu alanı olarak doğrulanmadı)"}
    return {
        "status": "RESOLVED", "location_kind": "parcel_centroid", "precision_note": PRECISION_NOTE,
        "geometry": info["geometry"], "geometry_type": info["geometry_type"],
        "source_crs": r["ds_crs"], "display_crs": "EPSG:4326",
        "latitude": info["latitude"], "longitude": info["longitude"],
        "parcel_area_m2": info["area_m2"], "parcel_area_basis": "geometry (LAEA)",
        "attribute_area_m2": attr_area,
        "data_source": r["source_label"], "dataset": r["ds_name"], "parcel_id": r["id"],
        "warnings": warnings, "candidates": [], "verified_fields": verified, "dataset_fields": dataset_fields,
        "message": status_note,
    }


def resolve(req: ResolveRequest) -> dict:
    # 5. yedek: kullanıcı elle koordinat girdi
    if req.manual is not None:
        m = req.manual
        warnings = [{"code": "MANUAL", "message": "Koordinat kullanıcı tarafından elle girildi; kaynak doğrulaması yok, "
                                                  "parsel merkezi ya da ölçülmüş konum olduğu iddia edilmez."}]
        if not geo.in_turkey(m.latitude, m.longitude):
            warnings.append({"code": "OUTSIDE_TURKEY",
                             "message": "Koordinat Türkiye sınırları dışında; enlem/boylam sırasını kontrol edin."})
        return {"status": "MANUAL", "location_kind": "manual", "geometry": None, "geometry_type": "Point",
                "source_crs": "EPSG:4326", "display_crs": "EPSG:4326", "latitude": m.latitude,
                "longitude": m.longitude, "parcel_area_m2": None, "attribute_area_m2": None,
                "data_source": SRC_MANUAL, "dataset": None, "parcel_id": None, "warnings": warnings,
                "candidates": [], "verified_fields": {}, "dataset_fields": {}, "message": m.note}

    with database.connect() as con:
        n_ds = con.execute("SELECT COUNT(*) FROM parcel_datasets").fetchone()[0]
        if req.parcel_id is not None:
            r = _parcel_row(con, req.parcel_id)
            if r is None:
                raise GISError("PARCEL_NOT_FOUND", f"Parsel bulunamadı: {req.parcel_id}", status_code=404)
            return _geometry_result(r, req, "Aday listesinden kullanıcı seçti")
        if n_ds == 0:
            return {"status": "NO_DATASET", "location_kind": None, "warnings": [], "candidates": [],
                    "message": "Yüklü parsel veri seti yok. GeoJSON veya Shapefile ZIP içe aktarın ya da "
                               "koordinatı elle girin. (Resmî bir dış kadastro servisi entegre değildir.)"}
        if not req.ada or not req.parsel:
            return {"status": "INSUFFICIENT_INPUT", "location_kind": None, "warnings": [], "candidates": [],
                    "message": "Çözümleme için ada ve parsel gerekli."}
        na, np_ = norm_parcel_no(req.ada), norm_parcel_no(req.parsel)
        rows = con.execute("""SELECT p.*, d.name AS ds_name, d.source_label, d.crs AS ds_crs
                              FROM parcels p JOIN parcel_datasets d ON d.id = p.dataset_id
                              WHERE p.ada_norm = ? AND p.parsel_norm = ?""", (na, np_)).fetchall()
    nm, nd, ni = norm_place(req.neighborhood), norm_place(req.district), norm_place(req.province)

    def ok(r):
        if nm and r["mahalle_norm"] and r["mahalle_norm"] != nm:
            return False
        if nd and r["ilce_norm"] and r["ilce_norm"] != nd:
            return False
        if ni and r["il_norm"] and r["il_norm"] != ni:
            return False
        return True

    matches = [r for r in rows if ok(r)]
    if not matches:
        hint = None
        if rows:
            hint = (f"Aynı ada/parsel {len(rows)} kayıtta var ancak mahalle/ilçe/il uyuşmuyor; "
                    "yanlış eşleşme riski nedeniyle otomatik seçilmedi.")
        return {"status": "NOT_FOUND", "location_kind": None, "warnings": [],
                "candidates": [_summary(r) for r in rows[:20]] if rows else [],
                "message": hint or "Yüklü veri setlerinde eşleşen parsel yok."}
    if len(matches) > 1:
        return {"status": "AMBIGUOUS", "location_kind": None, "warnings": [],
                "candidates": [_summary(r) for r in matches[:50]],
                "message": f"{len(matches)} eşleşme bulundu"
                           + ("" if nm else " (mahalle verilmediği için)") + "; birini seçin."}
    res = _geometry_result(matches[0], req)
    if not nm and matches[0]["mahalle_norm"]:
        res["warnings"].append({"code": "NO_NEIGHBORHOOD_FILTER",
                                "message": "İlandan mahalle alınamadığı için yalnızca ada/parsel ile eşleşti."})
    if nm and not matches[0]["mahalle_norm"]:
        res["warnings"].append({"code": "DATASET_NO_NEIGHBORHOOD",
                                "message": "Veri setinde bu parsel için mahalle bilgisi yok; mahalle doğrulanamadı."})
    return res


def get_parcel(parcel_id: int) -> Optional[dict]:
    with database.connect() as con:
        r = _parcel_row(con, parcel_id)
    if r is None:
        return None
    info = geo.analyze_geometry(json.loads(r["geometry_json"]), geo.parse_crs(r["ds_crs"]))
    return {**_summary(r), "dataset_id": r["dataset_id"], "source": r["source_label"], "source_crs": r["ds_crs"],
            "display_crs": "EPSG:4326", "attribute_area_m2": r["area_attr"], "properties": json.loads(r["props_json"]),
            **{k: info[k] for k in ("geometry", "geometry_type", "latitude", "longitude")},
            "parcel_area_m2": info["area_m2"], "location_kind": "parcel_centroid", "precision_note": PRECISION_NOTE}
