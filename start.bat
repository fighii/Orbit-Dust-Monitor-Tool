@echo off
REM =====================================================================
REM  Orbit Dust Monitor Tool - Launcher Utama (Windows)
REM  Cara pakai: klik dua kali file ini.
REM =====================================================================
setlocal EnableExtensions
chcp 65001 >nul
title Orbit Dust Monitor Tool
cd /d "%~dp0"

set "PYCMD="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD goto nopython

%PYCMD% "%~dp0script\automation_plot\launcher.py" %*
set "ERR=%errorlevel%"
if not "%ERR%"=="0" (
    echo.
    echo Program berhenti dengan error. Periksa pesan di atas atau kirim folder logs ke dukungan.
    echo.
    pause
    exit /b %ERR%
)
exit /b 0

:nopython
echo.
echo  ------------------------------------------------------------
echo   Python 3.8 atau lebih baru belum terpasang di komputer ini.
echo.
echo   1. Buka https://www.python.org/downloads/
echo   2. Unduh dan pasang Python 3 versi terbaru
echo   3. PENTING: centang "Add python.exe to PATH" saat memasang
echo   4. Jalankan start.bat ini lagi
echo  ------------------------------------------------------------
echo.
set "J="
set /p "J=Buka halaman unduhan Python sekarang? [y/t] (Enter = ya): "
if /i not "%J%"=="t" start "" "https://www.python.org/downloads/"
pause
exit /b 1
