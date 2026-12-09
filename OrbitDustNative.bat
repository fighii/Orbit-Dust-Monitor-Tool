@echo off
REM =====================================================================
REM  Orbit Dust Monitor - Native Desktop GUI Launcher (Windows)
REM =====================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "PYW="
pyw -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "PYW=pyw -3"
if not defined PYW (
    pythonw -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYW=pythonw"
)
if not defined PYW (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYW=python"
)

if not defined PYW (
    echo Python 3.8 atau lebih baru belum terpasang.
    echo Unduh di https://www.python.org/downloads/ dan centang "Add python.exe to PATH".
    pause
    exit /b 1
)

start "" %PYW% "%~dp0script\gui_app\native_app.py"
exit /b 0
