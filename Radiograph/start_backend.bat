
@echo off
title Radiograph Backend

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "VENV=%BACKEND%\venv"

echo ==========================================
echo       RADIOGRAPH BACKEND
echo ==========================================
echo.

if not exist "%BACKEND%\app.py" (
    echo [ERROR] Backend app.py not found.
    pause
    exit /b 1
)

if not exist "%VENV%\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found.
    echo Run Start_Radiograph.bat first.
    pause
    exit /b 1
)

echo Starting Flask backend...
echo Backend: http://127.0.0.1:5000
echo.

cd /d "%BACKEND%"
"%VENV%\Scripts\python.exe" app.py

pause
