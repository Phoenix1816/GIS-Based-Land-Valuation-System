from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ..schemas import ResolveRequest
from ..security import MAX_UPLOAD_BYTES
from ..services import geometry as geo
from ..services import parcel_store
from ..services.geometry import GISError

router = APIRouter(prefix="/api/parcels", tags=["parcels"])


def _read_upload(file: UploadFile, allowed_ext: tuple[str, ...]) -> bytes:
    name = (file.filename or "").lower()
    if not name.endswith(allowed_ext):
        raise GISError("BAD_FILE_TYPE", f"Dosya uzantısı {', '.join(allowed_ext)} olmalı.", status_code=415)
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise GISError("FILE_TOO_LARGE", f"Dosya {MAX_UPLOAD_BYTES // (1024 * 1024)} MB sınırını aşıyor.", status_code=413)
    if not data:
        raise GISError("EMPTY_FILE", "Dosya boş.")
    return data


def _parse_mapping(mapping: Optional[str]) -> Optional[dict]:
    if not mapping:
        return None
    try:
        m = json.loads(mapping)
        if not isinstance(m, dict) or not all(isinstance(k, str) and isinstance(v, (str, type(None))) for k, v in m.items()):
            raise ValueError
        return m
    except ValueError:
        raise GISError("INVALID_MAPPING", "mapping, {\"ada\": \"ALAN_ADI\", ...} biçiminde JSON olmalı.") from None


@router.post("/import-geojson", status_code=201, summary="GeoJSON parsel veri seti yükler (yerelde saklanır)")
def import_geojson(file: UploadFile = File(...), name: Optional[str] = Form(None),
                   crs: Optional[str] = Form(None, description="Dosyada CRS yoksa/yanlışsa geçersiz kılma, örn. EPSG:5254"),
                   mapping: Optional[str] = Form(None, description="JSON: mantıksal alan -> dosya alanı")):
    geo._need("shapely", "pyproj")
    data = _read_upload(file, (".geojson", ".json"))
    feats, declared, skipped = geo.read_geojson(data)
    return parcel_store.import_features(name=name or file.filename, kind="geojson", filename=file.filename,
                                        features=feats, declared_crs=declared, crs_override=crs,
                                        mapping=_parse_mapping(mapping), skipped=skipped)


@router.post("/import-shapefile", status_code=201, summary="Shapefile ZIP (.shp/.shx/.dbf[/.prj]) yükler")
def import_shapefile(file: UploadFile = File(...), name: Optional[str] = Form(None),
                     crs: Optional[str] = Form(None), mapping: Optional[str] = Form(None),
                     encoding: Optional[str] = Form(None, description="DBF kodlaması (örn. cp1254); boşsa otomatik"),
                     shp_name: Optional[str] = Form(None, description="ZIP'te birden çok shapefile varsa seçim")):
    data = _read_upload(file, (".zip",))
    feats, declared, skipped, info = geo.read_shapefile_zip(data, shp_name=shp_name, encoding=encoding, crs_override=crs)
    res = parcel_store.import_features(name=name or info["shapefile"], kind="shapefile", filename=file.filename,
                                       features=feats, declared_crs=declared, crs_override=crs,
                                       mapping=_parse_mapping(mapping), skipped=skipped)
    res["shapefile"] = info
    if not info["has_prj"] and not crs:
        res["warnings"].append(".prj yoktu; koordinatlar derece aralığında olduğu için EPSG:4326 varsayıldı.")
    return res


@router.post("/resolve", summary="Mahalle/ada/parsel için parseli çözer: geometri, koordinat, alan, kaynak, durum")
def resolve(req: ResolveRequest):
    if req.manual is None:
        geo._need("shapely", "pyproj")
    return parcel_store.resolve(req)


@router.get("/datasets", summary="Yüklü yerel veri setleri")
def datasets():
    return {"items": parcel_store.list_datasets()}


@router.delete("/datasets/{dataset_id}", summary="Veri setini ve parsellerini siler")
def delete_dataset(dataset_id: int):
    if not parcel_store.delete_dataset(dataset_id):
        raise HTTPException(404, f"Veri seti bulunamadı: {dataset_id}")
    return {"deleted": dataset_id}


@router.get("/{parcel_id}", summary="Tek parsel: EPSG:4326 geometri + merkez")
def get_parcel(parcel_id: int):
    geo._need("shapely", "pyproj")
    r = parcel_store.get_parcel(parcel_id)
    if r is None:
        raise HTTPException(404, f"Parsel bulunamadı: {parcel_id}")
    return r
