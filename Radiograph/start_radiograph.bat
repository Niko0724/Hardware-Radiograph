
@echo off
title Radiograph Launcher

echo ========================================
echo       RADIOGRAPH HARDWARE MONITOR
echo ========================================
echo.

echo [1/2] Starting Flask Backend...

start "Radiograph Backend" cmd /k "cd /d "%~dp0backend" && call venv\Scripts\activate.bat && set "PATH=%PATH%;C:\Program Files\smartmontools\bin" && python app.py"

timeout /t 3 /nobreak >nul

echo [2/2] Starting React Frontend...

start "Radiograph Frontend" cmd /k "cd /d "%~dp0frontend\vite-project" && npm run dev"

timeout /t 3 /nobreak >nul

echo.
echo ========================================
echo       RADIOGRAPH IS STARTING!
echo ========================================
echo.
echo Dashboard: http://localhost:5173
echo Backend:   http://127.0.0.1:5000
echo.

start http://localhost:5173

exit
