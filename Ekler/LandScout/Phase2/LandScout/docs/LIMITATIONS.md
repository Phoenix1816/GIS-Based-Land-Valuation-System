# Bilinen sınırlamalar (dürüst durum)

1. **Emlakjet adaptörü gerçek sayfada doğrulanmadı.** Geliştirme ortamından emlakjet.com'a erişim site tarafından reddedildi (ve aşılmadı). Adaptör CSS sınıflarına değil genel stratejilere (etiket/değer çiftleri, JSON-LD, meta, breadcrumb, açıklama başlığı) dayanır ve yalnızca **sentetik** bir sayfada, gerçek Chromium'da test edildi. İlk gerçek denemede bazı alanlar bulunamayabilir; yan paneldeki "Tanılama" çıktısı (değer içermez) hangi etiketlerin görüldüğünü gösterir ve etiket eş anlamlıları `extension-chrome/content/emlakjet.js` içindeki `SYNONYMS` tablosundan genişletilir.
2. **Sahibinden ve Hepsiemlak yalnızca yer tutucudur** (adaptör `implemented=false`).
3. **Resmî kadastro servisi (TKGM/MEGSİS/Parsel Sorgu) entegre edilmedi.** Yetkili bir API uydurulmaz; parsel çözümleme yalnızca kullanıcının yüklediği GeoJSON/Shapefile veri setleriyle ve elle koordinatla çalışır. Veri setlerini kullanım koşullarına uygun biçimde edinmek kullanıcının sorumluluğundadır.
4. **Koordinat = parsel ağırlık merkezidir** (poligon dışında kalırsa parsel içi temsilî nokta). Hisseli tapuda hissenin gerçek konumu değildir; ilan haritası konumu ve ölçülmüş konum ayrı kavramlardır ve üretilmez.
5. Alan, geometri merkezli Lambert eşit-alanlı izdüşümde hesaplanır; tapu alanından farklı olabilir (fark %5'i aşarsa uyarılır). Tapu alanı özniteliği veri setinden geliyorsa ayrı gösterilir.
6. GeoJSON'da CRS yoksa ve koordinatlar derece aralığındaysa EPSG:4326 (boylam, enlem) varsayılır. Derece dışıysa CRS istenir. Sonuç Türkiye sınırı dışına düşüyorsa içe aktarma reddedilir (yanlış CRS/eksen koruması). Eksenler otomatik "düzeltilmez".
7. Shapefile DBF kodlaması: `.cpg` → UTF-8 → cp1254 sırasıyla denenir; bozuk Türkçe karakter görürseniz "Gelişmiş → DBF kodlaması"nı (örn. `cp1254`) girin.
8. Python 3.14 uyumluluğu: shapely/pyproj/geopandas'ın 3.14 tekerlekleri **bu ortamda doğrulanamadı**. `setup.bat` GIS kurulumu başarısız olursa çekirdeği kurup uyarır; çözüm Python 3.13'lü yeni bir `.venv`'dir (Python sürümü sessizce değiştirilmez).
9. Yan panel varsayılan olarak `http://127.0.0.1:8000` için izinlidir (manifest `host_permissions`). Farklı port kullanırsanız manifest güncellenmelidir.
10. Yan panel yalnızca Emlakjet için sayfa erişim izni ister; diğer siteler `optional_host_permissions`'tadır ve adaptörleri henüz yoktur.
11. Tek ilan = tek parsel varsayılır (birleşik/çoklu parselli ilanlarda ada/parsel `AMBIGUOUS` olur ve kullanıcı seçer).
