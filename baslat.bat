@echo off
cd /d "%~dp0"
title Kafe QR Menu

rem Python'u bul: once "python", yoksa Windows'un "py" baslaticisi.
set "PY=python"
where python >nul 2>nul || set "PY=py"
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadi.
  echo https://www.python.org/downloads/ adresinden kurun ve kurulumda
  echo "Add python.exe to PATH" kutusunu isaretleyin. Sonra bu dosyayi tekrar acin.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Ilk kurulum: sanal ortam olusturuluyor...
  %PY% -m venv .venv
  if errorlevel 1 ( pause & exit /b 1 )
)

echo [2/3] Paketler kontrol ediliyor (ilk seferde biraz surebilir)...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Paketler kurulamadi. Internet baglantinizi kontrol edip tekrar deneyin.
  pause
  exit /b 1
)

if not exist "kafe.db" (
  echo Demo menu, masalar ve hesaplar olusturuluyor...
  ".venv\Scripts\python.exe" -m app.seed
  echo.
)

echo [3/3] Uygulama calisiyor: http://localhost:8000
echo   Mutfak ekrani : mutfak / mutfak12345
echo   Yonetim paneli: admin  / admin12345
echo Kapatmak icin bu pencereyi kapatin.
echo.
rem Sunucu acilsin diye 3 saniye bekleyip tarayiciyi ac.
start "" /min cmd /c "timeout /t 3 >nul & start http://localhost:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app
pause
