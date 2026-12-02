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
echo Dashboard berjalan di http://127.0.0.1:5000  (browser terbuka otomatis)
echo Biarkan jendela ini tetap terbuka. Tutup jendela untuk menghentikan dashboard.
echo.
set BUKA_BROWSER=1
%PY% dashboard\app.py
pause
