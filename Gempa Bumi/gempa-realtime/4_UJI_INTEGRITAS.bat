@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Folder .venv belum ada. Jalankan 1_SETUP.bat terlebih dahulu.
  pause
  exit /b 1
)
if not exist ".env" (
  echo File .env belum ada. Jalankan 1_SETUP.bat terlebih dahulu.
  pause
  exit /b 1
)
set PY=.venv\Scripts\python.exe
echo Menjalankan uji: revisi berlabel, duplikasi, payload tidak valid
echo (+ duplikasi respons USGS asli bila data\mentah\ sudah berisi berkas)
echo.
%PY% tests\jalankan_uji.py
echo.
echo Buka/refresh dashboard dan ambil screenshot SEKARANG,
echo lalu jalankan 5_HAPUS_DATA_UJI.bat sebelum sesi live.
pause
