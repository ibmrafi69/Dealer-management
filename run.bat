@echo off
title Aafia Enterprise - Dealer Management
cd /d "%~dp0"
echo ========================================================
echo   AAFIA ENTERPRISE - DEALER MANAGEMENT SYSTEM
echo ========================================================
echo.

set PYTHON_CMD=python
if exist "venv\Scripts\python.exe" (
    set PYTHON_CMD=venv\Scripts\python.exe
)

echo Starting application using %PYTHON_CMD% ...
%PYTHON_CMD% launcher.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Launcher encountered an issue. Starting directly with manage.py...
    %PYTHON_CMD% manage.py runserver 127.0.0.1:8000
)
pause
