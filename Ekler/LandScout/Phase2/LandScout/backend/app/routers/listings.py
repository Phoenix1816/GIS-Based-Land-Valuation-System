from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from .. import database
from ..schemas import AnalyzeRequest, AnalysisResponse, SaveListingRequest, ValidateRequest
from ..services import listing_store
from ..services.validation import build_analysis

router = APIRouter(prefix="/api/listings", tags=["listings"])


def _attach_duplicates(resp: AnalysisResponse, page_url: Optional[str], site: Optional[str]) -> AnalysisResponse:
    f = resp.fields
    with database.connect() as con:
        resp.duplicates = listing_store.find_duplicates(
            con, page_url=page_url, listing_no=f["ilan_no"].value, site=site, neighborhood=f["neighborhood"].value,
            ada=f["ada"].value, parsel=f["parsel"].value, price=f["price_tl"].value)
    return resp


@router.post("/analyze", response_model=AnalysisResponse,
             summary="Uzantının çıkardığı ham alanları normalleştirir, ada/parsel adaylarını açıklamadan arar")
def analyze(req: AnalyzeRequest):
    resp = build_analysis(req.site, req.page_url, req.fields, req.description)
    return _attach_duplicates(resp, req.page_url, req.site)


@router.post("/validate", response_model=AnalysisResponse, summary="Kullanıcı düzenlemelerinden sonra yeniden doğrular")
def validate(req: ValidateRequest):
    resp = build_analysis(req.site, req.page_url, req.fields, req.description)
    return _attach_duplicates(resp, req.page_url, req.site)


@router.post("", status_code=201, summary="Kullanıcı onaylı ilanı kaydeder (approved=true zorunlu)")
def save(req: SaveListingRequest):
    return listing_store.save_listing(req)


@router.get("", summary="Kayıtlı ilanları listeler")
def list_(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), q: Optional[str] = Query(None, max_length=100)):
    return listing_store.list_listings(limit, offset, q)


@router.get("/{listing_id}", summary="Bir ilanı kadastro ve doğrulama kayıtlarıyla getirir")
def get(listing_id: int):
    r = listing_store.get_listing(listing_id)
    if r is None:
        raise HTTPException(404, f"İlan bulunamadı: {listing_id}")
    return r
