@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found.
    echo         Please run setup.bat first to install dependencies and configure SafeZone AI.
    pause
    exit /b 1
)

set VENV_PY=.venv\Scripts\python.exe

if not exist ".env" (
    echo [WARNING] .env file not found. Run setup.bat first or copying .env.example...
    copy /Y .env.example .env >nul
)

set SAFEZONE_OFFLINE_RESEARCH=1

echo ======================================================================
echo   SafeZone AI - Starting Local Web Server
echo ======================================================================
echo.
"%VENV_PY%" -m scripts.install_datasets --verify-only
if errorlevel 1 (
    echo.
    echo [WARNING] One or more processed geographical databases are missing.
    echo           Chennai infrastructure scoring and offline V3 routing will report unavailable
    echo           until datasets are installed via:
    echo           .venv\Scripts\python.exe -m scripts.install_datasets
    echo.
)

echo [*] Launching SafeZone AI on http://127.0.0.1:5000 ...
"%VENV_PY%" -m backend.app
if errorlevel 1 (
    echo.
    echo [ERROR] Application exited with an error.
    pause
)
