export const FIELD_LABELS = {
  ilan_no: "İlan no", listing_date: "İlan tarihi", province: "İl", district: "İlçe", neighborhood: "Mahalle",
  property_type: "Emlak tipi", zoning_status: "İmar durumu", area_m2: "Alan (m²)", price_tl: "Fiyat (TL)",
  unit_tl_m2: "Birim fiyat (TL/m²)", kaks: "KAKS / Emsal", gabari: "Gabari", title_deed: "Tapu durumu",
  listed_by: "Kimden", ada: "Ada", parsel: "Parsel", pafta: "Pafta", parcel_area_m2: "Parsel alanı (m²)",
};
export const LISTING_KEYS = ["ilan_no", "listing_date", "property_type",
  "zoning_status", "area_m2", "price_tl", "unit_tl_m2", "kaks", "gabari", "title_deed", "listed_by"];
export const CADASTRAL_KEYS = ["province", "district", "neighborhood", "ada", "parsel", "pafta", "parcel_area_m2"];
export const COMPUTED = new Set(["unit_tl_m2"]);
export const ALL_KEYS = ["ilan_no", "listing_date", "province", "district", "neighborhood", "property_type",
  "zoning_status", "area_m2", "price_tl", "kaks", "gabari", "title_deed", "listed_by", "ada", "parsel", "pafta", "parcel_area_m2"];

export const STATUS_LABELS = {
  EXTRACTED: "Çıkarıldı", VERIFIED: "Doğrulandı", NOT_FOUND: "Bulunamadı", AMBIGUOUS: "Belirsiz", NEEDS_REVIEW: "İncelenmeli",
};
export const STATUS_HELP = {
  EXTRACTED: "Sayfadan/açıklamadan okundu ve ayrıştırıldı; henüz bağımsız doğrulanmadı.",
  VERIFIED: "Kullanıcı girdi/onayladı ya da kullanıcı veri setiyle eşleşti.",
  NOT_FOUND: "Sayfada bulunamadı (uydurulmaz). Elle girebilirsiniz.",
  AMBIGUOUS: "Birden fazla farklı aday var; birini seçin veya elle girin.",
  NEEDS_REVIEW: "Değer bulundu ancak zayıf eşleşme/ayrıştırma sorunu var; kontrol edin.",
};
export const SOURCE_LABELS = {
  "Listing page": "İlan sayfası", "Listing description": "İlan açıklaması", "Calculated": "Hesaplandı",
  "Manual user input": "Kullanıcı girdisi", "Authorized cadastral dataset": "Yetkili kadastro veri seti",
  "User-provided GeoJSON": "Kullanıcı GeoJSON'u", "User-provided Shapefile": "Kullanıcı Shapefile'ı",
  "Locally stored parcel dataset": "Yerel parsel veri seti",
};
export const LOCATION_KIND = {
  parcel_centroid: "Parsel ağırlık merkezi (ilan konumu / ölçülmüş mülk konumu değil)",
  manual: "Elle girilmiş koordinat (kaynak doğrulaması yok)",
};
export const RESOLVE_STATUS = {
  RESOLVED: "Çözüldü", NOT_FOUND: "Bulunamadı", AMBIGUOUS: "Belirsiz (birden fazla eşleşme)", NO_DATASET: "Veri seti yok",
  INSUFFICIENT_INPUT: "Eksik girdi", INVALID_GEOMETRY: "Geçersiz geometri", MANUAL: "Elle girildi",
};
export const SITE_ERRORS = {
  UNSUPPORTED_SITE: "Bu site desteklenmiyor. Şu an yalnızca Emlakjet ilan sayfaları analiz edilir.",
  ADAPTER_NOT_IMPLEMENTED: "Bu site için adaptör henüz uygulanmadı (yer tutucu).",
  NOT_A_LISTING_PAGE: "Bu bir ilan detay sayfası değil. Önce bir ilanı açın.",
  EXTRACT_FAILED: "Sayfa analiz edilirken hata oluştu.",
};
