
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
OUTPUT = BASE / "outputs/gis/data_dictionary.md"

if OUTPUT.exists():
    raise FileExistsError("data_dictionary.md zaten mevcut. Üzerine yazılmadı.")

sections = {
    "1. İlan ve hedef değişkenleri": [
        ("listing_id", "Benzersiz iç kayıt kimliği", "Tamsayı", "Veri tabanı"),
        ("listing_no", "İlan numarası", "Metin", "İlan kaydı"),
        ("listing_date", "İlan tarihi", "Tarih/metin", "İlan kaydı"),
        ("listing_url", "İlanın kaynak bağlantısı", "URL", "İlan kaydı; özel tutulmalı"),
        ("province", "İl", "Metin", "İlan kaydı"),
        ("district", "İlçe", "Metin", "İlan kaydı"),
        ("neighborhood", "Mahalle", "Metin", "İlan kaydı"),
        ("zoning_status", "İmar durumu", "Metin", "İlan kaydı"),
        ("property_type", "Taşınmaz türü", "Metin", "İlan kaydı"),
        ("area_m2", "Parsel alanı", "m²", "İlan kaydı"),
        ("price_tl", "İlan fiyatı", "TL", "İlan kaydı"),
        ("unit_tl_m2", "Birim alan fiyatı; fiyat / alan", "TL/m²", "Türetilmiş hedef değişken"),
        ("emsal", "Emsal (KAKS) bilgisi", "Metin", "İlan kaydı; çoğu kayıtta eksik"),
        ("gabari", "Yapı gabari bilgisi", "Metin", "İlan kaydı; çoğu kayıtta eksik"),
        ("title_deed", "Tapu bilgisi", "Metin", "İlan kaydı"),
        ("source_type", "İlanın kaynak türü", "Metin", "İlan kaydı"),
        ("listed_by", "İlanı veren taraf bilgisi", "Metin", "İlan kaydı; mevcut veri setinde boş"),
        ("site", "Kaynak platform/site bilgisi", "Metin", "İlan kaydı"),
    ],
    "2. Konum ve koordinat değişkenleri": [
        ("latitude", "Enlem", "Derece", "Coğrafi koordinat"),
        ("longitude", "Boylam", "Derece", "Coğrafi koordinat"),
        ("coordinate_source", "Koordinatın elde edilme yöntemi/kaynağı", "Metin", "Konum işleme kaydı"),
        ("projected_x", "Projeksiyon koordinatı X", "Metre", "EPSG:32636"),
        ("projected_y", "Projeksiyon koordinatı Y", "Metre", "EPSG:32636"),
        ("x", "Regresyon veri setindeki X koordinatı", "Metre", "projected_x kopyası"),
        ("y", "Regresyon veri setindeki Y koordinatı", "Metre", "projected_y kopyası"),
    ],
    "3. Sentinel-2 spektral değişkenleri": [
        ("NDVI", "Normalize edilmiş bitki örtüsü indeksi", "Boyutsuz", "Sentinel-2"),
        ("NDBI", "Normalize edilmiş yapılaşma indeksi", "Boyutsuz", "Sentinel-2"),
        ("MNDWI", "Modifiye normalize edilmiş su indeksi", "Boyutsuz", "Sentinel-2"),
        ("B2", "Mavi bant değeri", "Ürün ölçeğine bağlı", "Sentinel-2"),
        ("B3", "Yeşil bant değeri", "Ürün ölçeğine bağlı", "Sentinel-2"),
        ("B4", "Kırmızı bant değeri", "Ürün ölçeğine bağlı", "Sentinel-2"),
        ("B8", "Yakın kızılötesi bant değeri", "Ürün ölçeğine bağlı", "Sentinel-2"),
        ("B11", "Kısa dalga kızılötesi bant değeri", "Ürün ölçeğine bağlı", "Sentinel-2"),
        ("valid_spectral_data", "Spektral veri geçerlilik göstergesi", "Boolean", "Sentinel-2 işleme"),
        ("buffer_m_x", "Spektral veri çıkarımında kullanılan tampon mesafesi", "Metre", "Sentinel-2 işleme parametresi"),
        ("scale_m_x", "Spektral veri çıkarım ölçeği", "Metre", "Sentinel-2 işleme parametresi"),
    ],
    "4. VIIRS gece ışığı değişkenleri": [
        ("VIIRS_mean", "Tampon alanındaki ortalama gece ışığı radyansı", "Ürün birimi; metadata ile doğrulanmalı", "VIIRS"),
        ("VIIRS_min", "Minimum gece ışığı radyansı", "Ürün birimi; metadata ile doğrulanmalı", "VIIRS"),
        ("VIIRS_max", "Maksimum gece ışığı radyansı", "Ürün birimi; metadata ile doğrulanmalı", "VIIRS"),
        ("VIIRS_coverage_mean", "Geçerli gözlem/kapsama ortalaması", "Ürün tanımına bağlı", "VIIRS"),
        ("VIIRS_valid", "VIIRS verisi geçerlilik göstergesi", "Boolean", "VIIRS işleme"),
        ("buffer_m_y", "VIIRS çıkarım tampon mesafesi", "Metre", "VIIRS işleme parametresi"),
        ("scale_m_y", "VIIRS veri ölçeği", "Metre", "VIIRS işleme parametresi"),
    ],
    "5. Yükselti ve arazi eğimi değişkenleri": [
        ("elevation_mean", "Ortalama yükselti", "Metre", "Copernicus DEM GLO-30"),
        ("elevation_min", "Minimum yükselti", "Metre", "Copernicus DEM GLO-30"),
        ("elevation_max", "Maksimum yükselti", "Metre", "Copernicus DEM GLO-30"),
        ("slope_mean", "Ortalama arazi eğimi", "Derece", "DEM türevi"),
        ("slope_min", "Minimum arazi eğimi", "Derece", "DEM türevi"),
        ("slope_max", "Maksimum arazi eğimi", "Derece", "DEM türevi"),
        ("terrain_valid", "Arazi verisi geçerlilik göstergesi", "Boolean", "DEM işleme"),
    ],
    "6. OSM erişilebilirlik değişkenleri": [
        ("buffer_m", "OSM mesafe analizinde kullanılan tampon mesafesi", "Metre", "OpenStreetMap"),
        ("scale_m", "OSM mesafe analiz ölçeği", "Metre", "OpenStreetMap"),
        ("dist_nearest_road_m", "En yakın yola düz çizgi mesafesi", "Metre", "OpenStreetMap"),
        ("dist_major_road_m", "Ana yola düz çizgi mesafesi", "Metre", "OpenStreetMap"),
        ("dist_transit_m", "Toplu taşıma noktasına düz çizgi mesafesi", "Metre", "OpenStreetMap"),
        ("dist_school_m", "Okula düz çizgi mesafesi", "Metre", "OpenStreetMap"),
        ("dist_hospital_m", "Hastaneye düz çizgi mesafesi", "Metre", "OpenStreetMap"),
        ("dist_park_m", "Parka düz çizgi mesafesi", "Metre", "OpenStreetMap"),
        ("dist_water_m", "Su unsuruna düz çizgi mesafesi", "Metre", "OpenStreetMap"),
    ],
    "7. Dynamic World yapılaşma değişkenleri": [
        ("built_probability_mean", "Ortalama yapılaşmış alan olasılığı", "0-1 olasılık değeri", "Google Dynamic World"),
        ("builtup_pixel_share", "Yapılaşmış sınıf olarak gözlemlenen piksel payı", "0-1 pay değeri", "Google Dynamic World"),
        ("dw_observation_count", "Kullanılan geçerli gözlem sayısı", "Adet", "Google Dynamic World"),
    ],
}

lines = [
    "# Data Dictionary",
    "",
    "## Proje",
    "- Proje: A GIS and ML-Based Land Parcel Valuation System for Decision Support",
    "- Çalışma alanı: Gölbaşı, Türkiye",
    "- Kayıt sayısı: 157",
    "- Koordinat referans sistemi: EPSG:32636",
    "- Hedef değişken: unit_tl_m2 (TL/m²)",
    "",
    "## Genel açıklamalar",
    "- Bu sözlük, value_points_complete.gpkg veri setinin özniteliklerini açıklar.",
    "- listing_url ve ilan numaraları ham ilan verisiyle ilişkilendirilebilir; kamuya açık depoda paylaşılmamalıdır.",
    "- OSM mesafeleri ağ/seyahat mesafesi değil, düz çizgi mesafeleridir.",
    "- VIIRS radyans değerleri ekonomik aktivitenin doğrudan ölçümü değildir.",
    "- builtup_pixel_share, doğrudan arazi kullanım yüzdesi değil, gözlemlenen yapılaşmış piksel payıdır.",
    "- Sentinel-2 bant değerlerinin ölçek/birim ayrıntısı ürün metadata bilgisiyle birlikte değerlendirilmelidir.",
    "- Veri kaynaklarının tarih ve çözünürlük bilgileri ilgili indirme/işleme metadata kayıtlarıyla tamamlanmalıdır.",
    "",
]

for heading, rows in sections.items():
    lines.extend([f"## {heading}", "", "| Alan | Açıklama | Birim / tür | Kaynak |",
                  "|---|---|---|---|"])
    for name, description, unit, source in rows:
        lines.append(f"| `{name}` | {description} | {unit} | {source} |")
    lines.append("")

lines.extend([
    "## Veri kalitesi ve sınırlılıklar",
    "",
    "- Veri seti 157 ilan kaydından oluşmaktadır.",
    "- emsal ve gabari alanlarında önemli miktarda eksik değer bulunmaktadır.",
    "- listed_by alanı mevcut veri setinde tamamen boştur.",
    "- Koordinat ve çevresel özelliklerin doğruluğu, kullanılan kaynak verilerin kapsamı ve çözünürlüğüyle sınırlıdır.",
    "- Model sonuçları sınırlı örneklem nedeniyle keşifsel karar desteği olarak değerlendirilmelidir.",
    "",
    "## Kaynak tarihleri ve çözünürlük",
    "",
    "Sentinel-2, VIIRS, Copernicus DEM, OpenStreetMap ve Dynamic World veri kaynaklarının",
    "kesin edinim tarihleri ve ürün çözünürlükleri, ilgili indirme/işleme kayıtlarından",
    "doğrulanarak raporda ayrıca belirtilmelidir. Bu belgede doğrulanmamış tarihler",
    "ve çözünürlükler varsayılmamıştır.",
    "",
])

OUTPUT.write_text("\n".join(lines), encoding="utf-8")

print("DATA DICTIONARY OLUŞTURULDU")
print(OUTPUT)
print("Bölüm sayısı:", len(sections))
print("Tanımlanan alan:", sum(len(rows) for rows in sections.values()))
