"""Pydantic modelleri (API girdi/çıktıları)."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# ---- sabitler ---------------------------------------------------------------------------------
STATUS_EXTRACTED = "EXTRACTED"
STATUS_VERIFIED = "VERIFIED"
STATUS_NOT_FOUND = "NOT_FOUND"
STATUS_AMBIGUOUS = "AMBIGUOUS"
STATUS_NEEDS_REVIEW = "NEEDS_REVIEW"
STATUSES = (STATUS_EXTRACTED, STATUS_VERIFIED, STATUS_NOT_FOUND, STATUS_AMBIGUOUS, STATUS_NEEDS_REVIEW)
Status = Literal["EXTRACTED", "VERIFIED", "NOT_FOUND", "AMBIGUOUS", "NEEDS_REVIEW"]

SRC_PAGE = "Listing page"
SRC_DESCRIPTION = "Listing description"
SRC_CALCULATED = "Calculated"
SRC_MANUAL = "Manual user input"
SRC_AUTH_DATASET = "Authorized cadastral dataset"
SRC_GEOJSON = "User-provided GeoJSON"
SRC_SHAPEFILE = "User-provided Shapefile"
SRC_LOCAL_DATASET = "Locally stored parcel dataset"

# Alan anahtarları: (anahtar, grup)
LISTING_FIELDS = ["ilan_no", "listing_date", "province", "district", "neighborhood", "property_type",
                  "zoning_status", "area_m2", "price_tl", "kaks", "gabari", "title_deed", "listed_by"]
CADASTRAL_FIELDS = ["ada", "parsel", "pafta", "parcel_area_m2"]
COMPUTED_FIELDS = ["unit_tl_m2"]
ALL_FIELDS = LISTING_FIELDS + COMPUTED_FIELDS + CADASTRAL_FIELDS


# ---- alan seviyesi ----------------------------------------------------------------------------
class RawField(BaseModel):
    """Uzantıdan (veya kullanıcıdan) gelen ham alan."""
    model_config = ConfigDict(extra="ignore")
    raw: Optional[str] = Field(default=None, max_length=2000)
    source: Optional[str] = Field(default=None, max_length=100)
    candidates: list[str] = Field(default_factory=list, max_length=20)
    weak: bool = False            # zayıf sezgisel eşleşme (ör. breadcrumb sırası) -> NEEDS_REVIEW
    note: Optional[str] = Field(default=None, max_length=500)
    user_edited: bool = False     # kullanıcı elle değiştirdi
    confirmed: bool = False       # kullanıcı/veri seti doğruladı


class FieldResult(BaseModel):
    key: str
    value: Any = None
    raw: Optional[str] = None
    status: Status
    source: Optional[str] = None
    note: Optional[str] = None
    candidates: list[str] = Field(default_factory=list)


class Warning_(BaseModel):
    code: str
    message: str
    field: Optional[str] = None


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    site: str = Field(max_length=50)
    page_url: str = Field(max_length=2000)
    fields: dict[str, RawField] = Field(default_factory=dict)
    description: Optional[str] = Field(default=None, max_length=50_000)
    diagnostics: Optional[dict[str, Any]] = None


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    site: Optional[str] = Field(default=None, max_length=50)
    page_url: Optional[str] = Field(default=None, max_length=2000)
    fields: dict[str, RawField]
    description: Optional[str] = Field(default=None, max_length=50_000)


class DuplicateInfo(BaseModel):
    id: int
    listing_no: Optional[str] = None
    listing_url: Optional[str] = None
    reason: str
    certainty: Literal["exact", "possible"]


class AnalysisResponse(BaseModel):
    site: Optional[str] = None
    page_url: Optional[str] = None
    fields: dict[str, FieldResult]
    missing: list[str]
    warnings: list[Warning_]
    duplicates: list[DuplicateInfo] = Field(default_factory=list)
    shared_ownership_suspected: bool = False


# ---- parsel -----------------------------------------------------------------------------------
class ManualCoordinate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    note: Optional[str] = Field(default=None, max_length=300)


class ResolveRequest(BaseModel):
    province: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    neighborhood: Optional[str] = Field(default=None, max_length=150)
    ada: Optional[str] = Field(default=None, max_length=20)
    parsel: Optional[str] = Field(default=None, max_length=20)
    pafta: Optional[str] = Field(default=None, max_length=40)
    listing_area_m2: Optional[float] = Field(default=None, gt=0)
    shared_ownership: Optional[bool] = None
    parcel_id: Optional[int] = Field(default=None, description="Aday listesinden seçilen parsel")
    manual: Optional[ManualCoordinate] = None


class SaveCadastral(BaseModel):
    model_config = ConfigDict(extra="ignore")
    province: Optional[str] = None
    district: Optional[str] = None
    neighborhood: Optional[str] = None
    ada: Optional[str] = None
    parsel: Optional[str] = None
    pafta: Optional[str] = None
    parcel_area_m2: Optional[float] = None
    geometry: Optional[dict[str, Any]] = None       # EPSG:4326 GeoJSON geometri
    crs: Optional[str] = None                       # kaynak veri CRS'i
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    geometry_source: Optional[str] = None
    resolution_status: Optional[str] = None
    location_kind: Optional[str] = None
    parcel_id: Optional[int] = None


class SaveListingRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    approved: bool = Field(description="Kullanıcı onayı; false ise kayıt reddedilir")
    allow_duplicate: bool = False
    site: Optional[str] = Field(default=None, max_length=50)
    page_url: str = Field(max_length=2000)
    fields: dict[str, RawField]
    cadastral: Optional[SaveCadastral] = None
    review_notes: Optional[str] = Field(default=None, max_length=2000)
    raw_texts: dict[str, str] = Field(default_factory=dict, description="Alan -> özgün çıkarılan metin")
