# LandScout API (v0.2.0) — http://127.0.0.1:8000

Etkileşimli belge: `http://127.0.0.1:8000/docs`. Tüm hatalar: `{"error": {"code", "message", "details"}}`.
Yazma istekleri yalnızca `chrome-extension://…` / `moz-extension://…` kaynağından (veya kaynak başlığı olmayan yerel istemciden) kabul edilir; Host başlığı `127.0.0.1`/`localhost` olmalıdır. `LANDSCOUT_TOKEN` ortam değişkeni ayarlıysa `X-LandScout-Token` başlığı zorunludur.

| Yöntem / Yol | Açıklama | Başarı | Hatalar |
|---|---|---|---|
| `GET /api/health` | Phase 1 alanları (`status, version, db_path, listing_count`) + `dataset_count, parcel_count, schema_version, gis` | 200 | |
| `POST /api/listings/analyze` | Uzantının çıkardığı ham alanları normalleştirir; açıklamadan ada/parsel/pafta/tapu alanı arar; birim fiyatı hesaplar; mükerrer kontrolü | 200 | 422 |
| `POST /api/listings/validate` | Aynı mantık, kullanıcı düzenlemeleri sonrası (`user_edited`/`confirmed` bayrakları) | 200 | 422 |
| `POST /api/listings` | **`approved: true` zorunlu.** Yeniden doğrular, ilan + kadastro + alan doğrulama kayıtlarını tek işlemde yazar | 201 | 422 `NOT_APPROVED`, 409 `DUPLICATE` (`allow_duplicate:true` ile aşılır), 413, 500 |
| `GET /api/listings?limit&offset&q` | Liste | 200 | |
| `GET /api/listings/{id}` | İlan + kadastro (geometri dahil) + doğrulama kayıtları | 200 | 404 |
| `POST /api/parcels/resolve` | Mahalle/ada/parsel → geometri (EPSG:4326), enlem/boylam, alan, kaynak, durum. `manual` (elle koordinat) ve `parcel_id` (aday seçimi) destekler | 200 | 404, 422, 503 |
| `POST /api/parcels/import-geojson` | multipart: `file`, `name?`, `crs?`, `mapping?` (JSON) | 201 | 413, 415, 422 (`NEEDS_FIELD_MAPPING`, `NEEDS_CRS`, `CRS_MISMATCH`, `INVALID_GEOJSON`…), 503 |
| `POST /api/parcels/import-shapefile` | multipart: `file` (ZIP), `name?`, `crs?`, `mapping?`, `encoding?`, `shp_name?` | 201 | + `MULTIPLE_SHAPEFILES`, `INCOMPLETE_SHAPEFILE`, `ZIP_UNSAFE_PATH` |
| `GET /api/parcels/datasets` · `DELETE /api/parcels/datasets/{id}` | Yerel veri setleri | 200 | 404 |
| `GET /api/parcels/{id}` | Tek parsel (EPSG:4326 geometri + merkez) | 200 | 404 |

## Çözümleme durumları (`/parcels/resolve` → `status`)
`RESOLVED`, `NOT_FOUND`, `AMBIGUOUS` (adaylar `candidates`'ta), `NO_DATASET`, `INSUFFICIENT_INPUT`, `INVALID_GEOMETRY`, `MANUAL`.
`location_kind`: `parcel_centroid` (parsel ağırlık merkezi) veya `manual`. İlan haritası konumu ve ölçülmüş mülk konumu üretilmez.

## Alan durumları
`EXTRACTED`, `VERIFIED`, `NOT_FOUND`, `AMBIGUOUS`, `NEEDS_REVIEW` — yüzde/güven skoru yoktur. Kaynak sabitleri: `Listing page`, `Listing description`, `Calculated`, `Manual user input`, `Authorized cadastral dataset`, `User-provided GeoJSON`, `User-provided Shapefile`.

## Veritabanı (güvenli geçiş)
`listings` (Phase 1 tablosu korunur; `province, district, property_type, listed_by, site, approved_at` yoksa `ALTER TABLE ADD COLUMN` ile eklenir), `cadastral_records`, `field_validations`, `parcel_datasets`, `parcels`. Mevcut kayıtlar silinmez/değiştirilmez; `PRAGMA user_version` yalnızca 0 ise yazılır.
