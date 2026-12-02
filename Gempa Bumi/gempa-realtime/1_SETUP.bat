@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
echo ================================================================
echo   SETUP Pemantauan Gempa  (cukup dijalankan SEKALI)
echo ================================================================
echo.
echo [1/3] Mencari Python ...
set PYBASE=
where py >nul 2>nul && set PYBASE=py -3
if not defined PYBASE (
  where python >nul 2>nul && set PYBASE=python
)
if not defined PYBASE (
  echo Python tidak ditemukan. Instal dari https://www.python.org/downloads/
  echo dan CENTANG "Add Python to PATH" saat instalasi, lalu jalankan file ini lagi.
  pause
  exit /b 1
)
%PYBASE% -c "import sys; print('Python', sys.version.split()[0]); sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo Versi Python minimal 3.10. Instal versi terbaru dari python.org lalu ulangi.
  pause
  exit /b 1
)
echo.
echo [2/3] Membuat lingkungan .venv dan menginstal pustaka (butuh internet) ...
if not exist ".venv\Scripts\python.exe" (
  %PYBASE% -m venv .venv
  if errorlevel 1 (
    echo Gagal membuat .venv.
    pause
    exit /b 1
  )
)
.venv\Scripts\python.exe -m pip install --upgrade pip --quiet
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo Gagal menginstal pustaka. Periksa koneksi internet lalu ulangi.
  pause
  exit /b 1
)
echo.
echo [3/3] Menghubungkan ke PostgreSQL dan membuat database ...
.venv\Scripts\python.exe scripts\setup_env.py
echo.
pause
