@echo off
setlocal
cd /d "%~dp0"
title Katana S Mini Companion
where py >nul 2>&1
if not errorlevel 1 (
    py -3 katana_companion.py
) else (
    python katana_companion.py
)
if errorlevel 1 (
    echo.
    echo Katana Companion could not start. Install Python 3 with Tkinter and try again.
    pause
)
endlocal
