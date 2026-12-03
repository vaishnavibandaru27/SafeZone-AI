@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ======================================================================
echo   SafeZone AI - Portable Setup (Windows)
echo ======================================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.11+ was not found in PATH.
    echo         Install Python from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

for /f "tokens=*" %%v in ('python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"') do set PY_VER=%%v
echo [*] Detected Python %PY_VER%
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.11 or newer is required. Found %PY_VER%.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment in .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [*] Using existing .venv virtual environment.
)

set VENV_PY=.venv\Scripts\python.exe

echo [*] Upgrading pip and installing Python dependencies from requirements.txt ...
"%VENV_PY%" -m pip install --upgrade pip --quiet
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Check internet connection and requirements.txt.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [*] Creating .env from .env.example with a fresh random SECRET_KEY ...
    "%VENV_PY%" -c "import pathlib, secrets; txt = pathlib.Path('.env.example').read_text(encoding='utf-8'); txt = txt.replace('SECRET_KEY=', 'SECRET_KEY=' + secrets.token_hex(32), 1); pathlib.Path('.env').write_text(txt, encoding='utf-8')"
    if errorlevel 1 (
        echo [ERROR] Failed to generate .env file.
        pause
        exit /b 1
    )
) else (
    echo [*] Existing .env file found; preserving current configuration.
)

echo [*] Initializing fresh local SQLite database schema ...
"%VENV_PY%" -m database.init_db
if errorlevel 1 (
    echo [ERROR] Database initialization failed.
    pause
    exit /b 1
)

echo [*] Checking processed geographical databases ...
"%VENV_PY%" -m scripts.install_datasets --verify-only >nul 2>&1
if errorlevel 1 (
    echo [*] Attempting automated installation from SafeZone_Processed_Datasets.zip ...
    "%VENV_PY%" -m scripts.install_datasets
    if errorlevel 1 (
        echo.
        echo [WARNING] Processed geographical databases are not yet installed or failed verification.
        echo           Place SafeZone_Processed_Datasets.zip in this folder or parent folder and run:
        echo           .venv\Scripts\python.exe -m scripts.install_datasets --archive path\to\SafeZone_Processed_Datasets.zip
        echo           Or download it from the GitHub Release v1.0.0-academic-preview.
    )
) else (
    "%VENV_PY%" -m scripts.install_datasets --verify-only
)

echo.
echo [+] Setup completed. Run start.bat to launch the SafeZone AI web application.
echo     Optional: Create a local admin account with:
echo     .venv\Scripts\python.exe -m scripts.provision_admin
echo.
pause
