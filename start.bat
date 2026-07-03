@echo off
setlocal

:: Check for python in standard locations or in path
set "PYTHON_EXE="

if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=venv\Scripts\python.exe"
) else (
    python --version >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=python"
    )
)

if "%PYTHON_EXE%"=="" (
    echo [ERROR] Python was not found on your system!
    echo Please make sure Python is installed and added to your system PATH.
    pause
    exit /b 1
)

:: Create virtual environment if it does not exist
if not exist venv (
    echo [Lead Finder] Creating virtual environment...
    echo Using Python executable: %PYTHON_EXE%
    "%PYTHON_EXE%" -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

:: Activate the venv
echo [Lead Finder] Activating virtual environment...
call venv\Scripts\activate.bat
if errorlevel 1 (
    echo [ERROR] Failed to activate virtual environment.
    pause
    exit /b 1
)

:: Install dependencies
echo [Lead Finder] Installing/updating requirements...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:: Start the app
echo [Lead Finder] Checking for old instances on port 8000...
FOR /F "tokens=5" %%a IN ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') DO (
    echo [Lead Finder] Closing old process with PID %%a...
    taskkill /f /pid %%a >nul 2>&1
)

echo [Lead Finder] Starting backend server...
echo Open your browser at http://localhost:8000
python main.py

pause
