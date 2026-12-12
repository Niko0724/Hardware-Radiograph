
@echo off
setlocal

title Radiograph Launcher

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "FRONTEND=%ROOT%frontend\vite-project"
set "VENV=%BACKEND%\venv"

echo ==========================================
echo       RADIOGRAPH HARDWARE MONITOR
echo ==========================================
echo.

:: Check Python
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    pause
    exit /b 1
)

:: Check Node.js and npm
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js is not installed.
    pause
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm is not available.
    pause
    exit /b 1
)

:: Check backend folder
if not exist "%BACKEND%\app.py" (
    echo [ERROR] Backend app.py not found.
    pause
    exit /b 1
)

:: Check frontend folder
if not exist "%FRONTEND%\package.json" (
    echo [ERROR] Frontend package.json not found.
    pause
    exit /b 1
)

echo [1/4] Checking Python environment...

if not exist "%VENV%\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv "%VENV%"
    if errorlevel 1 goto ERROR
)

echo Installing backend requirements...
"%VENV%\Scripts\python.exe" -m pip install -r "%BACKEND%\requirements.txt"
if errorlevel 1 goto ERROR

echo.
echo [2/4] Checking frontend dependencies...

if not exist "%FRONTEND%\node_modules" (
    echo Installing frontend packages...
    pushd "%FRONTEND%"
    call npm ci
    if errorlevel 1 (
        popd
        goto ERROR
    )
    popd
)

echo.
echo [3/4] Starting backend...

start "Radiograph Backend" /min cmd /k "cd /d ""%BACKEND%"" && ""%VENV%\Scripts\python.exe"" app.py"

timeout /t 3 /nobreak >nul

echo Starting frontend...

start "Radiograph Frontend" /min cmd /k "cd /d ""%FRONTEND%"" && npm run dev"

timeout /t 5 /nobreak >nul

echo.
echo [4/4] Opening Radiograph...

start "" "http://localhost:5173"

echo.
echo ==========================================
echo       RADIOGRAPH IS STARTING!
echo ==========================================
echo.
echo Dashboard: http://localhost:5173
echo Backend:   http://127.0.0.1:5000
echo.
echo You can close this launcher window.
echo Backend and frontend run separately.
echo.

exit /b 0

:ERROR
echo.
echo [ERROR] Radiograph could not be started.
echo Check the messages above.
pause
exit /b 1
