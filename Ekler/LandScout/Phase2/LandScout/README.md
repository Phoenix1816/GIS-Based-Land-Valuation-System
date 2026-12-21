# LandScout (Phase 2)
Kullanıcı tetiklemeli ilan analizi → ada/parsel → yerel GeoJSON/Shapefile ile parsel çözümleme → doğrulama → **kullanıcı onayıyla** SQLite'a kayıt.
Otomatik tarama/toplu toplama yoktur; yalnızca o an açık sayfa, düğmeye basınca analiz edilir. Satıcı adı/telefon okunmaz.

- Windows kurulum ve kullanım: `README-WINDOWS.md`
- API: `docs/API.md` · Sınırlamalar: `docs/LIMITATIONS.md` · Deneme adımları: `docs/TEST-PROCEDURE.md`
- Testler: `run-tests.bat` (backend: `backend/tests`, uzantı: `tests-extension`)

Linux/fish: `cd backend; python -m venv .venv; source .venv/bin/activate.fish; pip install -r requirements.txt; uvicorn app.main:app --host 127.0.0.1 --port 8000`
Chrome: chrome://extensions → Geliştirici modu → Paketlenmemiş öğe yükle → `extension-chrome/`
(`extension/` Firefox/Zen için Phase 1 sürümüdür; Phase 2'de güncellenmedi.)
