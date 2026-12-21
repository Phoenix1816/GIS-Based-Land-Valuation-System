# LandScout — Windows Kurulum (Phase 2)

Gereken: Python 3.10+ (Add python.exe to PATH), Chrome/Edge.

## 1. Backend
1. `setup.bat` (bir kez; yeni GIS paketleri için Phase 1 kurulumu olanlar da yeniden çalıştırmalı). Mevcut `.venv` ve `data\listings.db` korunur.
   GIS paketleri kurulamazsa betik uyarır; backend yine açılır ama parsel çözümleme/içe aktarma kapalı kalır (bkz. docs\LIMITATIONS.md madde 8).
2. `start-backend.bat` (pencere açık kalmalı). Mevcut Land Data Collector veritabanı için: `start-backend.bat "C:\Yol\listings.db"`.
   Açılışta tablolar **güvenli şekilde** genişletilir (mevcut kayıtlar silinmez).
3. `http://127.0.0.1:8000/api/health` → `"status":"ok"`, `"gis"` altında shapely/pyproj/geopandas sürümleri görünmeli.

Elle komutlar (PowerShell):
```
cd LandScout\backend
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 2. Uzantıyı yükleme / güncelleme
- İlk kez: `chrome://extensions` → Geliştirici modu → "Paketlenmemiş öğe yükle" → `extension-chrome`.
- Phase 1'den güncelleme: klasördeki dosyaları değiştirin, `chrome://extensions`'ta LandScout kartında **yenile (⟳)** düğmesine basın. Sürüm 0.2.0 görünmeli. Yeni izinler (scripting, emlakjet.com) onay isteyebilir.
- İsteğe bağlı sıkılaştırma: uzantı kimliğinizi kopyalayıp backend'i `set LANDSCOUT_EXT_ID=<kimlik>` ile başlatın; paylaşımlı belirteç için `set LANDSCOUT_TOKEN=<gizli>` (panelde "Belirteç" kutusuna da yazın).

## 3. Kullanım
`docs\TEST-PROCEDURE.md` dosyasına bakın.

## Sorun giderme
- Rozet "bağlantı yok": backend penceresi açık mı? Port 8000 başka program tarafından kullanılıyor olabilir.
- "GIS paketleri eksik": `backend\.venv\Scripts\pip install -r requirements.txt`; hata veren paketi bildirin.
- Analiz "Bu sayfada çalışma izni yok": yalnızca emlakjet.com ilan sayfalarında çalışır.
