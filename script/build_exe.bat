@echo off
REM =====================================================================
REM  Build OrbitDustApp.exe (Portable Windows Native App via PyInstaller)
REM  Jalankan sekali di Windows untuk menghasilkan OrbitDustApp.exe
REM =====================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0.."

set "PYCMD="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
    echo Python 3.8+ belum terpasang. Pasang Python lalu ulangi.
    pause
    exit /b 1
)

set "BUILD_VENV=%~dp0gui_app\.build_venv"
if not exist "%BUILD_VENV%\Scripts\python.exe" (
    echo Membuat lingkungan build PyInstaller...
    %PYCMD% -m venv "%BUILD_VENV%"
    if errorlevel 1 goto fail
)

echo Memasang Flet, PyInstaller, dan pustaka plot (openpyxl, matplotlib, numpy)...
"%BUILD_VENV%\Scripts\python.exe" -m pip install --upgrade pip >nul
"%BUILD_VENV%\Scripts\python.exe" -m pip install flet pyinstaller openpyxl matplotlib numpy
if errorlevel 1 goto fail

echo Mengompilasi OrbitDustApp.exe (Flet Desktop, 100%% Portabel)...
"%BUILD_VENV%\Scripts\flet.exe" pack "%~dp0gui_app\flet_app.py" ^
    -y ^
    --name OrbitDustApp ^
    --icon "%~dp0gui_app\assets\icon.ico" ^
    --product-name "Orbit Dust Monitor Tool" ^
    --file-description "Orbit Dust Monitor Desktop GUI" ^
    --hidden-import orbit_dust_tool ^
    --hidden-import import_sdcard ^
    --hidden-import runner ^
    --hidden-import build_readings ^
    --hidden-import main ^
    --hidden-import openpyxl ^
    --hidden-import matplotlib ^
    --hidden-import numpy ^
    -- ^
    --paths "%~dp0gui_app" ^
    --paths "%~dp0calibration_and_upload" ^
    --paths "%~dp0automation_plot"
if errorlevel 1 goto fail

copy /Y "%~dp0..\dist\OrbitDustApp.exe" "%~dp0..\OrbitDustApp.exe" >nul
if errorlevel 1 goto fail
echo.
echo SELESAI! File portabel berhasil dibuat: OrbitDustApp.exe
echo Anda bisa menyalin seluruh folder ini dan klik dua kali OrbitDustApp.exe.
pause
exit /b 0

:fail
echo.
echo Build gagal. Periksa pesan error di atas.
pause
exit /b 1
