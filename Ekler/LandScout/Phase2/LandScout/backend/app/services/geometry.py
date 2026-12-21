"""GIS çekirdeği: CRS tespiti, dönüşüm, geometri doğrulama, ağırlık merkezi, alan.

shapely / pyproj / geopandas yalnızca burada ve ihtiyaç anında içe aktarılır; kurulu değilse
backend yine açılır ve GIS uç noktaları 503 + kurulum ipucu döner.

Kurallar:
  * Dönüşümler `always_xy=True` ile yapılır: x = boylam/doğu, y = enlem/kuzey (GeoJSON sırası). EPSG:4326'nın
    resmi eksen sırası (enlem, boylam) KULLANILMAZ.
  * Alan, geometri merkezli Lambert eşit-alanlı (LAEA) izdüşümünde hesaplanır.
  * Ağırlık merkezi poligonun dışına düşerse temsilî nokta (representative_point) kullanılır ve bildirilir.
  * Koordinatlar uydurulmaz; ters/yanlış CRS tespiti halinde uyarı verilir, otomatik düzeltme yapılmaz.
"""
from __future__ import annotations

import io
import json
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Optional

from .textnorm import key_fold

TURKEY_BBOX = (25.6, 35.8, 44.9, 42.2)  # lon_min, lat_min, lon_max, lat_max (kaba sınır)
MAX_FEATURES = 250_000
MAX_ZIP_UNCOMPRESSED = 400 * 1024 * 1024
MAX_ZIP_FILES = 200
SHAPEFILE_EXTS = {".shp", ".shx", ".dbf", ".prj", ".cpg"}
SUGGESTED_CRS = "Örn. TUREF TM dilimleri EPSG:5253–5259 (TM27…TM45), Web Mercator EPSG:3857; kaynağın .prj / üst verisine bakın."


class GISUnavailable(RuntimeError):
    pass


class GISError(Exception):
    """Kullanıcıya gösterilebilir, yapılandırılmış GIS hatası."""

    def __init__(self, code: str, message: str, details: Any = None, status_code: int = 422):
        super().__init__(message)
        self.code, self.message, self.details, self.status_code = code, message, details, status_code


def gis_versions() -> dict[str, Optional[str]]:
    out: dict[str, Optional[str]] = {}
    for mod in ("shapely", "pyproj", "geopandas", "pyogrio"):
        try:
            out[mod] = __import__(mod).__version__
        except Exception:
            out[mod] = None
    return out


def _need(*mods: str):
    missing = []
    for m in mods:
        try:
            __import__(m)
        except Exception:
            missing.append(m)
    if missing:
        raise GISUnavailable("Eksik GIS paketi: " + ", ".join(missing) +
                             ". Kurulum: backend\\.venv\\Scripts\\pip install -r requirements.txt")


# ------------------------------------------------------------------ CRS
def parse_crs(value: str):
    _need("pyproj")
    from pyproj import CRS
    from pyproj.exceptions import CRSError
    try:
        return CRS.from_user_input(str(value).strip())
    except CRSError as e:
        raise GISError("INVALID_CRS", f"Geçersiz CRS: {value!r}", SUGGESTED_CRS) from e


def crs_label(crs) -> str:
    auth = crs.to_authority()
    return f"{auth[0]}:{auth[1]}" if auth else crs.to_wkt()


def _walk_coords(geom: dict):
    t = geom.get("type")
    c = geom.get("coordinates")
    if t == "Point":
        yield c
    elif t in ("LineString", "MultiPoint"):
        yield from c
    elif t in ("Polygon", "MultiLineString"):
        for ring in c:
            yield from ring
    elif t == "MultiPolygon":
        for poly in c:
            for ring in poly:
                yield from ring


def _bounds_of(geoms: list[dict]) -> Optional[tuple[float, float, float, float]]:
    xs, ys = [], []
    for g in geoms:
        for pt in _walk_coords(g):
            xs.append(pt[0]); ys.append(pt[1])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _looks_geographic(b) -> bool:
    return b is not None and -180 <= b[0] <= b[2] <= 180 and -90 <= b[1] <= b[3] <= 90


def detect_crs(geoms: list[dict], declared: Optional[str], override: Optional[str]):
    """(CRS, etiket, kaynak) döner. Sıra: kullanıcı geçersiz kılma > dosyada bildirilen > derece aralığı sezgisi."""
    if override:
        c = parse_crs(override)
        return c, crs_label(c), "override"
    if declared:
        c = parse_crs(declared)
        return c, crs_label(c), "declared"
    b = _bounds_of(geoms)
    if _looks_geographic(b):
        c = parse_crs("EPSG:4326")
        return c, "EPSG:4326", "assumed-geographic"
    raise GISError("NEEDS_CRS", "Koordinatlar derece aralığında değil ve dosyada CRS bilgisi yok; CRS belirtin.",
                   {"bounds": b, "hint": SUGGESTED_CRS})


def _transformer(src_crs, dst="EPSG:4326"):
    from pyproj import Transformer
    return Transformer.from_crs(src_crs, dst, always_xy=True)


def check_dataset_extent(geoms: list[dict], crs) -> tuple[float, float, float, float]:
    """Veri setinin 4326 sınır kutusunu hesaplar; Türkiye ile kesişmiyorsa (yanlış CRS/eksen) hata verir."""
    _need("pyproj")
    b = _bounds_of(geoms)
    if b is None:
        raise GISError("EMPTY_DATASET", "Dosyada geometri bulunamadı.")
    t = _transformer(crs)
    xs, ys = t.transform([b[0], b[2], b[0], b[2]], [b[1], b[1], b[3], b[3]])
    lb = (min(xs), min(ys), max(xs), max(ys))
    tb = TURKEY_BBOX
    if any(v != v or abs(v) == float("inf") for v in lb) or lb[2] < tb[0] or lb[0] > tb[2] or lb[3] < tb[1] or lb[1] > tb[3]:
        raise GISError("CRS_MISMATCH",
                       "Veri seti Türkiye sınırlarının dışında kalıyor; CRS veya eksen sırası (boylam/enlem) yanlış olabilir.",
                       {"bounds_epsg4326": lb, "crs": crs_label(crs), "hint": SUGGESTED_CRS})
    return lb


# ------------------------------------------------------------------ geometri analizi
def _polygonal_only(geom):
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.ops import unary_union
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom
    parts = [g for g in getattr(geom, "geoms", []) if isinstance(g, (Polygon, MultiPolygon))]
    return unary_union(parts) if parts else None


def analyze_geometry(geom_dict: dict, src_crs, *, round_digits: int = 7) -> dict:
    """Kaynak CRS'teki Polygon/MultiPolygon'u çözümler.

    Döner: geometry (EPSG:4326 GeoJSON), geometry_type, latitude, longitude, area_m2, centroid_inside,
    was_repaired, validity_note.
    """
    _need("shapely", "pyproj")
    from pyproj import CRS
    from shapely.geometry import mapping, shape
    from shapely.ops import transform
    from shapely.validation import explain_validity, make_valid

    try:
        g = shape(geom_dict)
    except Exception as e:
        raise GISError("INVALID_GEOMETRY", f"Geometri okunamadı: {e}") from e
    if g.is_empty:
        raise GISError("INVALID_GEOMETRY", "Boş geometri")
    if g.geom_type not in ("Polygon", "MultiPolygon"):
        raise GISError("UNSUPPORTED_GEOMETRY", f"Yalnızca Polygon/MultiPolygon desteklenir, gelen: {g.geom_type}")

    repaired, note = False, None
    if not g.is_valid:
        note = explain_validity(g)
        g = _polygonal_only(make_valid(g))
        repaired = True
        if g is None or g.is_empty:
            raise GISError("INVALID_GEOMETRY", f"Geometri onarılamadı: {note}")

    to4326 = _transformer(src_crs).transform
    g4326 = transform(to4326, g)
    minx, miny, maxx, maxy = g4326.bounds
    if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90) or any(v != v for v in (minx, miny, maxx, maxy)):
        raise GISError("INVALID_GEOMETRY", "Dönüştürülen koordinatlar geçerli derece aralığında değil (CRS hatalı olabilir).")

    lon0, lat0 = (minx + maxx) / 2, (miny + maxy) / 2
    laea = CRS.from_proj4(f"+proj=laea +lat_0={lat0} +lon_0={lon0} +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs")
    fwd = _transformer("EPSG:4326", laea).transform
    back = _transformer(laea, "EPSG:4326").transform
    gp = transform(fwd, g4326)
    area = float(gp.area)
    c = gp.centroid
    inside = bool(gp.covers(c))
    if not inside:
        c = gp.representative_point()
    lon, lat = back(c.x, c.y)

    def _round(x, y, z=None):  # shapely.ops.transform koordinat DİZİLERİ verir
        return (tuple(round(v, round_digits) for v in x), tuple(round(v, round_digits) for v in y))

    out_geom = mapping(transform(_round, g4326))
    return {
        "geometry": json.loads(json.dumps(out_geom)),  # tuple -> list
        "geometry_type": g4326.geom_type,
        "latitude": round(lat, round_digits), "longitude": round(lon, round_digits),
        "area_m2": round(area, 2), "centroid_inside": inside,
        "was_repaired": repaired, "validity_note": note,
    }


def in_turkey(lat: float, lon: float) -> bool:
    return TURKEY_BBOX[1] <= lat <= TURKEY_BBOX[3] and TURKEY_BBOX[0] <= lon <= TURKEY_BBOX[2]


# ------------------------------------------------------------------ alan adı eşlemesi
FIELD_ALIASES: dict[str, set[str]] = {
    "ada": {"ada", "adano", "adanumarasi", "adanumara", "adakodu"},
    "parsel": {"parsel", "parselno", "parselnumarasi", "parselnumara", "parselkodu"},
    "mahalle": {"mahalle", "mahalleadi", "mahallead", "mahalleismi", "mah", "mahalleadı", "mahallesi", "koy", "koyadi"},
    "pafta": {"pafta", "paftano", "paftaadi", "paftaad", "paftanumarasi"},
    "il": {"il", "iladi", "ilad", "ilismi", "province"},
    "ilce": {"ilce", "ilceadi", "ilcead", "ilceismi", "district"},
    "alan": {"alan", "tapualani", "tapualan", "parselalani", "alanm2", "yuzolcumu", "yuzolcum", "area", "tapualanim2",
             "resmialan", "kadastroalani"},
}
REQUIRED_MAPPING = ("ada", "parsel")


def detect_field_mapping(prop_names: list[str]) -> dict[str, Optional[str]]:
    """Özellik adlarından {mantıksal alan: gerçek alan adı}. Eşleşme yoksa None. Sabit şema varsayılmaz."""
    mapping: dict[str, Optional[str]] = {k: None for k in FIELD_ALIASES}
    for logical, aliases in FIELD_ALIASES.items():
        for name in prop_names:
            if key_fold(name) in aliases:
                mapping[logical] = name
                break
    return mapping


def collect_property_names(features: list[dict]) -> list[str]:
    seen: dict[str, None] = {}
    for f in features[:2000]:
        for k in (f.get("properties") or {}):
            seen.setdefault(k)
    return list(seen)


def sample_values(features: list[dict], names: list[str], n: int = 3) -> dict[str, list]:
    out = {k: [] for k in names}
    for f in features[:200]:
        for k in names:
            v = (f.get("properties") or {}).get(k)
            if v is not None and len(out[k]) < n and str(v) not in map(str, out[k]):
                out[k].append(v)
    return out


# ------------------------------------------------------------------ dosya okuma
def read_geojson(data: bytes) -> tuple[list[dict], Optional[str], int]:
    """(özellikler, bildirilen CRS, atlanan sayı). Yalnızca Polygon/MultiPolygon özellikleri alınır."""
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise GISError("INVALID_GEOJSON", f"Geçerli bir JSON/GeoJSON dosyası değil: {e}") from e
    if not isinstance(doc, dict) or "type" not in doc:
        raise GISError("INVALID_GEOJSON", "GeoJSON nesnesi 'type' alanı içermeli.")
    declared = None
    crs = doc.get("crs")
    if isinstance(crs, dict):
        declared = (crs.get("properties") or {}).get("name")
    if doc["type"] == "FeatureCollection":
        feats = doc.get("features")
        if not isinstance(feats, list):
            raise GISError("INVALID_GEOJSON", "FeatureCollection 'features' dizisi içermeli.")
    elif doc["type"] == "Feature":
        feats = [doc]
    else:
        raise GISError("INVALID_GEOJSON", "Özellik (Feature) taşımayan GeoJSON, ada/parsel eşleştirmesi için kullanılamaz.")
    if len(feats) > MAX_FEATURES:
        raise GISError("TOO_MANY_FEATURES", f"En fazla {MAX_FEATURES} özellik desteklenir.", status_code=413)
    out, skipped = [], 0
    for f in feats:
        g = f.get("geometry") if isinstance(f, dict) else None
        if not isinstance(g, dict) or g.get("type") not in ("Polygon", "MultiPolygon") or not g.get("coordinates"):
            skipped += 1
            continue
        out.append({"properties": f.get("properties") or {}, "geometry": g})
    if not out:
        raise GISError("NO_POLYGONS", "Dosyada Polygon/MultiPolygon özelliği bulunamadı.")
    return out, declared, skipped


def _safe_members(zf: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_ZIP_FILES:
        raise GISError("ZIP_TOO_MANY_FILES", "ZIP içinde çok fazla dosya var.", status_code=413)
    if sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
        raise GISError("ZIP_TOO_LARGE", "ZIP açıldığında çok büyük (zip-bomb koruması).", status_code=413)
    out = {}
    for i in infos:
        p = PurePosixPath(i.filename.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts:
            raise GISError("ZIP_UNSAFE_PATH", f"ZIP içinde güvensiz yol: {i.filename!r}")
        if p.suffix.lower() in SHAPEFILE_EXTS and not p.name.startswith(("._", ".")) and "__MACOSX" not in p.parts:
            out[str(p)] = i
    return out


def list_shapefiles_in_zip(data: bytes) -> dict[str, dict[str, zipfile.ZipInfo]]:
    """{kök yol/ad (uzantısız): {'.shp': info, ...}}"""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise GISError("INVALID_ZIP", "Geçerli bir ZIP dosyası değil.") from e
    groups: dict[str, dict[str, zipfile.ZipInfo]] = {}
    for name, info in _safe_members(zf).items():
        p = PurePosixPath(name)
        groups.setdefault(str(p.with_suffix("")), {})[p.suffix.lower()] = info
    return {k: v for k, v in groups.items() if ".shp" in v}


def _decode_ok(gdf) -> bool:
    for col in gdf.columns:
        if col == "geometry":
            continue
        for v in gdf[col].head(500):
            if isinstance(v, str) and ("�" in v or re.search(r"Ã.|Ä[±°Ÿ]|Å[ŸžŒ]", v)):
                return False
    return True


def read_shapefile_zip(data: bytes, *, shp_name: Optional[str] = None, encoding: Optional[str] = None,
                       crs_override: Optional[str] = None) -> tuple[list[dict], Optional[str], int, dict]:
    """ZIP içindeki shapefile'ı okur. (özellikler, bildirilen CRS etiketi, atlanan, bilgi)"""
    _need("geopandas", "shapely", "pyproj")
    import geopandas as gpd

    groups = list_shapefiles_in_zip(data)
    if not groups:
        raise GISError("NO_SHAPEFILE", "ZIP içinde .shp dosyası bulunamadı.")
    if shp_name:
        key = next((k for k in groups if k == shp_name or PurePosixPath(k).name == shp_name.removesuffix(".shp")), None)
        if key is None:
            raise GISError("SHAPEFILE_NOT_FOUND", f"ZIP içinde {shp_name!r} bulunamadı.", sorted(groups))
    elif len(groups) > 1:
        raise GISError("MULTIPLE_SHAPEFILES", "ZIP birden fazla shapefile içeriyor; birini seçin.", sorted(groups))
    else:
        key = next(iter(groups))
    parts = groups[key]
    missing = [e for e in (".shx", ".dbf") if e not in parts]
    if missing:
        raise GISError("INCOMPLETE_SHAPEFILE", "Shapefile bileşenleri eksik: " + ", ".join(missing), status_code=422)

    zf = zipfile.ZipFile(io.BytesIO(data))
    with tempfile.TemporaryDirectory(prefix="landscout_shp_") as tmp:
        base = Path(tmp) / "data"
        for ext, info in parts.items():
            with zf.open(info) as src:
                chunk = src.read(MAX_ZIP_UNCOMPRESSED + 1)
            if len(chunk) > MAX_ZIP_UNCOMPRESSED:
                raise GISError("ZIP_TOO_LARGE", "ZIP içindeki dosya çok büyük (zip-bomb koruması).", status_code=413)
            (base.with_suffix(ext)).write_bytes(chunk)
        shp = str(base.with_suffix(".shp"))
        tried = []
        enc_list = [encoding] if encoding else []
        if not encoding:
            if ".cpg" in parts:
                enc_list.append(base.with_suffix(".cpg").read_text(errors="ignore").strip() or "utf-8")
            enc_list += ["utf-8", "cp1254"]
        gdf, used = None, None
        for enc in enc_list:
            try:
                g = gpd.read_file(shp, encoding=enc)
            except Exception as e:  # bozuk kodlama ya da bozuk dosya
                tried.append(f"{enc}: {e}")
                continue
            gdf, used = g, enc
            if encoding or _decode_ok(g):
                break
        if gdf is None:
            raise GISError("SHAPEFILE_READ_ERROR", "Shapefile okunamadı.", tried)

    if len(gdf) > MAX_FEATURES:
        raise GISError("TOO_MANY_FEATURES", f"En fazla {MAX_FEATURES} özellik desteklenir.", status_code=413)
    declared = None
    if gdf.crs is not None:
        declared = crs_label(gdf.crs)
    out, skipped = [], 0
    for rec in gdf.iterfeatures(na="null", drop_id=True):
        g = rec.get("geometry")
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
            skipped += 1
            continue
        out.append({"properties": json.loads(json.dumps(rec.get("properties") or {}, default=str)),
                    "geometry": json.loads(json.dumps(g))})
    if not out:
        raise GISError("NO_POLYGONS", "Shapefile içinde Polygon/MultiPolygon bulunamadı.")
    return out, declared, skipped, {"shapefile": key, "encoding": used, "has_prj": ".prj" in parts}
