@echo off
title NEXORA AI - Frontend (React + Vite on port 5173)
echo ============================================
echo   NEXORA AI - Starting React + Vite Frontend
echo ============================================
echo.

cd /d "%~dp0frontend"

where npm >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js / npm is not installed or not in PATH.
    pause
    exit /b 1
)

if not exist "node_modules" (
    echo [INFO] Installing frontend dependencies...
    call npm install
)

echo Frontend URL : http://127.0.0.1:5173
echo Make sure start_backend.bat is also running on port 8000!
echo.
call npm run dev -- --host 127.0.0.1 --port 5173
pause
