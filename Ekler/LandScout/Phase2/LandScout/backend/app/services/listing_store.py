"""Onaylanmış ilanların SQLite'a güvenli yazılması, mükerrer kontrolü, okuma."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlsplit

from .. import database
from ..schemas import (ALL_FIELDS, DuplicateInfo, FieldResult, RawField, SaveCadastral, SaveListingRequest,
                       STATUS_NEEDS_REVIEW, STATUS_VERIFIED)
from .textnorm import norm_parcel_no, norm_place
from .validation import validate_fields

MAX_GEOMETRY_JSON = 2_000_000
ALLOWED_GEOMETRY_TYPES = {"Polygon", "MultiPolygon", "Point"}


class SaveError(Exception):
    def __init__(self, code: str, message: str, details=None, status_code: int = 422):
        super().__init__(message)
        self.code, self.message, self.details, self.status_code = code, message, details, status_code


def normalize_url(url: Optional[str]) -> str:
    """Sorgu parametresi, parça ve sondaki '/' atılır; mükerrer kontrolü ve saklama için."""
    if not url:
        return ""
    u = urlsplit(url.strip())
    return f"{u.scheme.lower()}://{u.netloc.lower()}{u.path.rstrip('/')}"


def find_duplicates(con: sqlite3.Connection, *, page_url: Optional[str], listing_no: Optional[str],
                    site: Optional[str], neighborhood: Optional[str], ada: Optional[str], parsel: Optional[str],
                    price: Optional[float] = None) -> list[DuplicateInfo]:
    out: dict[int, DuplicateInfo] = {}
    nurl = normalize_url(page_url)
    if nurl:
        for r in con.execute("SELECT id, listing_no, listing_url FROM listings WHERE listing_url LIKE ?",
                             (nurl + "%",)):
            if normalize_url(r["listing_url"]) == nurl:
                out[r["id"]] = DuplicateInfo(id=r["id"], listing_no=r["listing_no"], listing_url=r["listing_url"],
                                             reason="Aynı ilan adresi", certainty="exact")
    if listing_no:
        q, args = "SELECT id, listing_no, listing_url FROM listings WHERE listing_no = ?", [str(listing_no)]
        if site:
            q += " AND (source_type = ? OR source_type IS NULL)"
            args.append(site)
        for r in con.execute(q, args):
            out.setdefault(r["id"], DuplicateInfo(id=r["id"], listing_no=r["listing_no"],
                                                  listing_url=r["listing_url"], reason="Aynı ilan numarası",
                                                  certainty="exact"))
    if ada and parsel and neighborhood:
        na, np_, nm = norm_parcel_no(ada), norm_parcel_no(parsel), norm_place(neighborhood)
        for r in con.execute("""SELECT l.id, l.listing_no, l.listing_url, c.neighborhood, c.ada, c.parsel
                                FROM cadastral_records c JOIN listings l ON l.id = c.listing_id
                                WHERE c.ada IS NOT NULL AND c.parsel IS NOT NULL"""):
            if (norm_parcel_no(r["ada"]), norm_parcel_no(r["parsel"]), norm_place(r["neighborhood"])) == (na, np_, nm):
                out.setdefault(r["id"], DuplicateInfo(
                    id=r["id"], listing_no=r["listing_no"], listing_url=r["listing_url"],
                    reason="Aynı mahalle/ada/parsel için başka bir kayıt var (farklı ilan olabilir)",
                    certainty="possible"))
    return list(out.values())


def _v(fields: dict[str, FieldResult], key: str):
    return fields[key].value


def _check_geometry(c: SaveCadastral) -> Optional[str]:
    if c.geometry is None:
        return None
    if not isinstance(c.geometry, dict) or c.geometry.get("type") not in ALLOWED_GEOMETRY_TYPES \
            or "coordinates" not in c.geometry:
        raise SaveError("INVALID_GEOMETRY", "Geometri GeoJSON Polygon/MultiPolygon/Point olmalı")
    s = json.dumps(c.geometry, separators=(",", ":"))
    if len(s) > MAX_GEOMETRY_JSON:
        raise SaveError("GEOMETRY_TOO_LARGE", "Geometri çok büyük", status_code=413)
    return s


def _coord_status(c: SaveCadastral) -> tuple[str, str]:
    if c.latitude is None or c.longitude is None:
        return STATUS_NEEDS_REVIEW, "Koordinat yok"
    if c.resolution_status == "MANUAL":
        return STATUS_VERIFIED, "Kullanıcı elle girdi (kesin konum kanıtı değil)"
    if c.resolution_status == "RESOLVED":
        return STATUS_VERIFIED, ("Parsel veri setiyle eşleşti; koordinat parsel merkezidir "
                                 "(kesin ölçülmüş mülk konumu değildir)")
    return STATUS_NEEDS_REVIEW, f"Çözümleme durumu: {c.resolution_status or 'bilinmiyor'}"


def save_listing(req: SaveListingRequest) -> dict:
    if not req.approved:
        raise SaveError("NOT_APPROVED", "Kayıt için kullanıcı onayı gerekli (approved=true).")
    if not normalize_url(req.page_url):
        raise SaveError("INVALID_URL", "Geçerli bir ilan adresi gerekli.")

    fields, warnings, _, _ = validate_fields(req.fields, None)
    c = req.cadastral or SaveCadastral()
    geom_json = _check_geometry(c)

    with database.connect() as con:
        dups = find_duplicates(con, page_url=req.page_url, listing_no=_v(fields, "ilan_no"), site=req.site,
                               neighborhood=_v(fields, "neighborhood"), ada=_v(fields, "ada"),
                               parsel=_v(fields, "parsel"), price=_v(fields, "price_tl"))
        exact = [d for d in dups if d.certainty == "exact"]
        if exact and not req.allow_duplicate:
            raise SaveError("DUPLICATE", "Bu ilan zaten kayıtlı.", [d.model_dump() for d in dups], 409)

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        lat, lon = c.latitude, c.longitude
        coord_src = None
        if lat is not None and lon is not None:
            coord_src = f"{c.geometry_source or 'unknown'}|{c.location_kind or 'unknown'}"
        try:
            cur = con.execute(
                """INSERT INTO listings (listing_no, listing_date, listing_url, province, district, neighborhood,
                       property_type, zoning_status, area_m2, price_tl, unit_tl_m2, emsal, gabari, title_deed,
                       listed_by, source_type, site, latitude, longitude, coordinate_source, approved_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (_v(fields, "ilan_no"), _v(fields, "listing_date"), normalize_url(req.page_url),
                 _v(fields, "province"), _v(fields, "district"), _v(fields, "neighborhood"),
                 _v(fields, "property_type"), _v(fields, "zoning_status"), _v(fields, "area_m2"),
                 _v(fields, "price_tl"), _v(fields, "unit_tl_m2"),
                 None if _v(fields, "kaks") is None else str(_v(fields, "kaks")),
                 _v(fields, "gabari"), _v(fields, "title_deed"), _v(fields, "listed_by"),
                 req.site, req.site, lat, lon, coord_src, now))
            lid = cur.lastrowid
            parcel_area = _v(fields, "parcel_area_m2")
            if parcel_area is None:
                parcel_area = c.parcel_area_m2
            con.execute(
                """INSERT INTO cadastral_records (listing_id, province, district, neighborhood, ada, parsel, pafta,
                       parcel_area_m2, geometry_geojson, crs, latitude, longitude, geometry_source,
                       resolution_status, location_kind, parcel_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (lid, _v(fields, "province"), _v(fields, "district"), _v(fields, "neighborhood"),
                 None if _v(fields, "ada") is None else str(_v(fields, "ada")),
                 None if _v(fields, "parsel") is None else str(_v(fields, "parsel")),
                 _v(fields, "pafta"), parcel_area, geom_json, c.crs, lat, lon, c.geometry_source,
                 c.resolution_status, c.location_kind, c.parcel_id))
            rows = []
            for k in ALL_FIELDS:
                f = fields[k]
                raw_text = (req.raw_texts.get(k) or f.raw)
                note = f.note
                if k in ("ada", "parsel") and req.review_notes:
                    note = (note + " | " if note else "") + req.review_notes
                if k == "parcel_area_m2" and f.value is None and c.parcel_area_m2:
                    rows.append((lid, k, str(c.parcel_area_m2), None, c.geometry_source, STATUS_NEEDS_REVIEW,
                                 "Geometriden hesaplanan alan; tapu (parsel) alanı olarak doğrulanmadı"))
                    continue
                rows.append((lid, k, None if f.value is None else str(f.value), raw_text, f.source, f.status, note))
            cst, cnote = _coord_status(c)
            if c.latitude is not None:
                rows.append((lid, "coordinates", f"{c.latitude:.7f},{c.longitude:.7f}", None,
                             c.geometry_source, cst, cnote))
            con.executemany(
                """INSERT INTO field_validations (listing_id, field_name, field_value, raw_text, source, status,
                                                   review_notes) VALUES (?,?,?,?,?,?,?)""", rows)
            con.commit()
        except sqlite3.Error as e:
            con.rollback()
            raise SaveError("DB_ERROR", f"Veritabanı hatası: {e}", status_code=500) from e
    return {"id": lid, "duplicates": [d.model_dump() for d in dups], "warnings": [w.model_dump() for w in warnings],
            "saved_at": now}


def list_listings(limit: int = 50, offset: int = 0, q: Optional[str] = None) -> dict:
    where, args = "", []
    if q:
        like = f"%{q}%"
        where = "WHERE listing_no LIKE ? OR neighborhood LIKE ? OR listing_url LIKE ? OR district LIKE ?"
        args = [like, like, like, like]
    with database.connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM listings {where}", args).fetchone()[0]
        rows = con.execute(f"SELECT * FROM listings {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                           [*args, limit, offset]).fetchall()
    return {"total": total, "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}


def get_listing(listing_id: int) -> Optional[dict]:
    with database.connect() as con:
        row = con.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if row is None:
            return None
        cad = con.execute("SELECT * FROM cadastral_records WHERE listing_id = ?", (listing_id,)).fetchall()
        val = con.execute("SELECT field_name, field_value, raw_text, source, status, review_notes "
                          "FROM field_validations WHERE listing_id = ? ORDER BY id", (listing_id,)).fetchall()
    cadastral = []
    for r in cad:
        d = dict(r)
        g = d.pop("geometry_geojson", None)
        d["geometry"] = json.loads(g) if g else None
        cadastral.append(d)
    return {"listing": dict(row), "cadastral": cadastral, "validations": [dict(v) for v in val]}
