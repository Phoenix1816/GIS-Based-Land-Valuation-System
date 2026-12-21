@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
echo [1/3] Python kontrol ediliyor...
where py >nul 2>nul
if %errorlevel%==0 (set PYCMD=py -3) else (set PYCMD=python)
%PYCMD% --version
if errorlevel 1 (
  echo HATA: Python bulunamadi. https://www.python.org/downloads/ adresinden kurun ^(kurulumda "Add python.exe to PATH" kutusunu isaretleyin^).
  pause
  exit /b 1
)
echo [2/3] Sanal ortam olusturuluyor...
if not exist .venv %PYCMD% -m venv .venv
echo [3/3] Bagimliliklar kuruluyor...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo HATA: Kurulum basarisiz. Yukaridaki hata mesajini gonderin.
  pause
  exit /b 1
)
echo.
echo Kurulum tamam. Simdi start-backend.bat dosyasini calistirin.
pause
