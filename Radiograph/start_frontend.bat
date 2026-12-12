
@echo off
title Radiograph Frontend

set "ROOT=%~dp0"
set "FRONTEND=%ROOT%frontend\vite-project"

echo ==========================================
echo       RADIOGRAPH FRONTEND
echo ==========================================
echo.

if not exist "%FRONTEND%\package.json" (
    echo [ERROR] Frontend package.json not found.
    pause
    exit /b 1
)

if not exist "%FRONTEND%\node_modules" (
    echo [ERROR] Frontend dependencies not found.
    echo Run Start_Radiograph.bat first.
    pause
    exit /b 1
)

cd /d "%FRONTEND%"

echo Starting Vite development server...
echo Dashboard: http://localhost:5173
echo.

call npm run dev

pause
