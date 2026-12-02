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
echo Mengambil data USGS selama 3 menit (polling tiap 60 detik) ...
echo Respons asli disimpan di data\mentah\ sebagai sampel data aktual.
echo.
%PY% collector\kolektor.py live --durasi 3 --simpan-mentah --catatan "Uji sumber"
echo.
echo Berhasil bila tiap baris berisi status=ok. Lanjut: 3_DASHBOARD.bat
pause
