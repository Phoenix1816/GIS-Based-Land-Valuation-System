@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
echo [1/4] Python kontrol ediliyor...
where py >nul 2>nul
if %errorlevel%==0 (set PYCMD=py -3) else (set PYCMD=python)
%PYCMD% --version
if errorlevel 1 (
  echo HATA: Python bulunamadi. https://www.python.org/downloads/ adresinden kurun ^(kurulumda "Add python.exe to PATH" kutusunu isaretleyin^).
  pause
  exit /b 1
)
echo [2/4] Sanal ortam olusturuluyor...
if not exist .venv %PYCMD% -m venv .venv
echo [3/4] Cekirdek bagimliliklar kuruluyor ^(FastAPI, uvicorn, pydantic^)...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-core.txt
if errorlevel 1 (
  echo HATA: Cekirdek kurulum basarisiz. Yukaridaki hata mesajini gonderin.
  pause
  exit /b 1
)
echo [4/4] GIS bagimliliklari kuruluyor ^(shapely, pyproj, geopandas^)...
pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo UYARI: GIS paketleri kurulamadi. Backend calisir ancak parsel cozumleme ve GeoJSON/Shapefile
  echo ice aktarma DEVRE DISI kalir. Hangi paketin basarisiz oldugunu yukaridan okuyun; Python 3.14 icin
  echo tekerlek ^(wheel^) bulunmayan bir paket olabilir. Cozum: Python 3.13 ile yeni .venv olusturun.
  pause
  exit /b 0
)
echo.
echo Kurulum tamam. Simdi start-backend.bat dosyasini calistirin.
pause
