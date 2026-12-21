# Uçtan uca deneme (Emlakjet)

Önkoşul: `setup.bat` çalıştırıldı, `start-backend.bat` açık, uzantı Chrome'a yüklendi (bkz. README-WINDOWS.md).

1. Yan panelde **A** bölümü yeşil "bağlı" olmalı; GIS uyarısı yoksa shapely/pyproj/geopandas kurulu demektir.
2. (Parsel çözümleme için) **F → Parsel veri seti yükle**: GeoJSON veya Shapefile ZIP seçin. Ada/parsel alanları otomatik bulunamazsa eşleme formu açılır. CRS dosyada yoksa ve koordinatlar metre cinsindeyse CRS kutusuna kodu yazın.
   Hızlı deneme için `docs/sample-parcels.geojson` kullanılabilir (uydurma, İstanbul civarında 1 parsel: Yunus Emre mah., ada 1234, parsel 56 — gerçek bir parsel değildir).
3. Chrome'da **elle** bir Emlakjet **ilan detay** sayfası açın (`https://www.emlakjet.com/ilan/...`). Liste sayfalarında analiz reddedilir.
4. LandScout simgesine tıklayın → **B → Sayfayı analiz et**.
5. Alanları inceleyin: durum rozetleri (Çıkarıldı / Belirsiz / İncelenmeli / Bulunamadı), kaynaklar, uyarılar. Yanlış/eksik alanı elle düzeltin (rozet "Düzenlendi" olur; kaynak "Kullanıcı girdisi"). Hisseli tapu uyarısını okuyun.
6. Ada/parsel `Belirsiz` ise aday çiplerinden birini seçin ya da elle girin. Mahalle/il/ilçe'yi **C**'de doğrulayın.
7. **C → Parseli çöz**. Sonuç **D**'de: enlem/boylam (EPSG:4326), geometri türü, kaynak CRS, veri kaynağı, şematik önizleme. Eşleşme yoksa/belirsizse mesaj ve adaylar görünür; gerekirse "Elle koordinat gir".
8. **E**'de tabloyu kontrol edin; **Yeniden doğrula**.
9. **F → JSON indir / GeoJSON indir / Koordinatı kopyala** (isteğe bağlı).
10. **G**: onay kutusunu işaretleyin → **Onaylı ilanı kaydet**. Başarılıysa "Kaydedildi: #id". Aynı ilanı yeniden kaydetmeyi deneyin → mükerrer uyarısı.
11. Kontrol: tarayıcıda `http://127.0.0.1:8000/api/listings` ve `/api/listings/1`.

Adaptör bir alanı bulamazsa: **B → Tanılama**'yı kopyalayıp (yalnızca etiket adları içerir) paylaşın.
