# LandScout — Windows Kurulum (Phase 1)

Gereken: Python 3.10 veya üstü (python.org; kurulumda "Add python.exe to PATH" işaretli olsun) ve Chrome ya da Edge.

## 1. Backend
1. Zip'i bir klasöre çıkarın (ör. `C:\LandScout`).
2. `setup.bat` dosyasına çift tıklayın (bir kez yapılır).
3. `start-backend.bat` dosyasına çift tıklayın. Pencere açık kalmalı.
   - Mevcut Land Data Collector veritabanını kullanmak için PowerShell/CMD'de:
     `start-backend.bat "C:\...\Land Data Collector\data\listings.db"`
   - Belirtmezseniz `LandScout\data\listings.db` adlı yeni boş bir dosya oluşur.
4. Tarayıcıda `http://127.0.0.1:8000/api/health` açın; `"status":"ok"` görmelisiniz.

## 2. Uzantıyı yükleme (Chrome / Edge)
1. Chrome: `chrome://extensions` — Edge: `edge://extensions`
2. Geliştirici modunu açın.
3. "Paketlenmemiş öğe yükle" / "Load unpacked" → `extension-chrome` klasörünü seçin.
4. Araç çubuğundaki LandScout simgesine tıklayın; yan panelde yeşil "bağlı" rozeti görünmeli.

(`extension` klasörü Firefox/Zen içindir, Windows'ta kullanmanıza gerek yok.)

## Sorun giderme
- "Python bulunamadı": Python'u PATH seçeneğiyle yeniden kurun.
- Port 8000 kullanımda: açık başka bir start-backend penceresini kapatın.
- Rozet "bağlantı yok": backend penceresi açık mı, health adresi açılıyor mu kontrol edin.
- Kurulum hatası: setup.bat penceresindeki hatayı gönderin.
