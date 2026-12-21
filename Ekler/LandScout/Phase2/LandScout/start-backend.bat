@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
if not exist .venv\Scripts\activate.bat (
  echo Once setup.bat dosyasini calistirin.
  pause
  exit /b 1
)
rem Gercek Land Data Collector veritabanini kullanmak icin:
rem   start-backend.bat "C:\Yol\Land Data Collector\data\listings.db"
if not "%~1"=="" set "LDC_DB_PATH=%~1"
call .venv\Scripts\activate.bat
echo Backend baslatiliyor: http://127.0.0.1:8000  ^(durdurmak icin Ctrl+C^)
if defined LDC_DB_PATH echo Veritabani: %LDC_DB_PATH%
uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
