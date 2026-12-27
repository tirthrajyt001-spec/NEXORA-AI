@echo off
title NEXORA AI - Backend (FastAPI on port 8000)
echo ============================================
echo   NEXORA AI - Starting FastAPI Backend
echo ============================================
echo.

cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found at backend\.venv
    echo Please create it first:
    echo   cd backend
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [WARN] backend\.env not found. Copying from .env.example...
    copy ".env.example" ".env" >nul
    echo [ACTION REQUIRED] Please set a strong random JWT_SECRET_KEY in backend\.env
    echo.
    pause
    exit /b 1
)

if not exist "app\ml\artifacts\task_classifier.joblib" (
    echo [INFO] ML model artifact missing. Training multilingual classifier...
    ".venv\Scripts\python.exe" -m app.ml.train
)

echo Backend URL : http://127.0.0.1:8000
echo Swagger UI  : http://127.0.0.1:8000/docs
echo.
".venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
pause
