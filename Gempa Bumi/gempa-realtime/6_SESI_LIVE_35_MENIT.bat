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
echo ================================================================
echo   SESI LIVE UTAMA - 35 menit
echo ================================================================
echo  Sebelum mulai:
echo   - Sinkronkan jam: Settings ^> Time ^& language ^> Sync now
echo   - Matikan sleep laptop dan colok charger
echo   - Jalankan 3_DASHBOARD.bat di jendela lain
echo  Selama sesi:
echo   - Sekitar menit ke-15 matikan Wi-Fi 2-3 menit lalu nyalakan lagi
echo     (uji gangguan koneksi), screenshot dashboard saat GANGGUAN dan AKTIF
echo.
pause
%PY% collector\kolektor.py live --durasi 35 --simpan-mentah --catatan "Sesi observasi utama"
echo.
echo Sesi selesai. Menyimpan hasil query ke folder logs ...
%PY% scripts\ekspor_hasil.py
pause
