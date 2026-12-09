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

echo Memasang PyInstaller...
"%BUILD_VENV%\Scripts\python.exe" -m pip install --upgrade pip >nul
"%BUILD_VENV%\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 goto fail

echo Mengompilasi OrbitDustApp.exe...
"%BUILD_VENV%\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --onefile ^
    --windowed ^
    --name OrbitDustApp ^
    --paths "%~dp0gui_app" ^
    --paths "%~dp0calibration_and_upload" ^
    --paths "%~dp0automation_plot" ^
    --hidden-import orbit_dust_tool ^
    --hidden-import import_sdcard ^
    --hidden-import ui_widgets ^
    "%~dp0gui_app\native_app.py"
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
