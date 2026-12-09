@echo off
REM =====================================================================
REM  Orbit Dust Monitor - Native Desktop GUI Launcher (Windows, Flet)
REM =====================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0.."

REM 1. Prefer project venv if flet is installed there
if exist "%~dp0automation_plot\.venv\Scripts\pythonw.exe" (
    "%~dp0automation_plot\.venv\Scripts\python.exe" -c "import flet" >nul 2>nul
    if not errorlevel 1 (
        start "" "%~dp0automation_plot\.venv\Scripts\pythonw.exe" "%~dp0gui_app\flet_app.py"
        exit /b 0
    )
)

set "PYW="
set "PYC="
pyw -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if not errorlevel 1 (
    set "PYW=pyw -3"
    set "PYC=py -3"
)
if not defined PYW (
    pythonw -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
    if not errorlevel 1 (
        set "PYW=pythonw"
        set "PYC=python"
    )
)
if not defined PYW (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
    if not errorlevel 1 (
        set "PYW=python"
        set "PYC=python"
    )
)

if not defined PYW (
    echo Python 3.9 atau lebih baru belum terpasang.
    echo Unduh di https://www.python.org/downloads/ dan centang "Add python.exe to PATH".
    pause
    exit /b 1
)

REM 2. Launch Flet app if installed; otherwise fall back to Tkinter native_app.py
%PYC% -c "import flet" >nul 2>nul
if not errorlevel 1 (
    start "" %PYW% "%~dp0gui_app\flet_app.py"
) else (
    start "" %PYW% "%~dp0gui_app\native_app.py"
)
exit /b 0
