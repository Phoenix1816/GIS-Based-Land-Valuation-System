# LandScout (Phase 1)
Backend (fish):
    cd backend; python -m venv .venv; source .venv/bin/activate.fish
    pip install -r requirements.txt
    uvicorn app.main:app --host 127.0.0.1 --port 8000
Zen/Firefox: about:debugging#/runtime/this-firefox -> Load Temporary Add-on -> extension/manifest.json
Chrome/Chromium: chrome://extensions -> Geliştirici modu -> Paketlenmemiş öğe yükle -> extension-chrome/
