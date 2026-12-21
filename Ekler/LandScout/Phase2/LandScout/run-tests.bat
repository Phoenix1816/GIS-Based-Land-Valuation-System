@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
call .venv\Scripts\activate.bat
pip install -r requirements-dev.txt
python -m pytest tests -v
cd /d "%~dp0"
rem Uzanti testleri icin bir kez: python -m playwright install chromium
python -m pytest tests-extension -v
pause
