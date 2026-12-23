@echo off
rem Double-click to open the dashboard. The first run installs everything into .venv.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    py -3 -m venv .venv || python -m venv .venv || (
        echo Python 3.10 or newer is required: https://www.python.org/downloads/
        pause
        exit /b 1
    )
)

fc /b requirements.txt ".venv\installed.txt" >nul 2>&1 || (
    echo [2/3] Installing packages. This can take a few minutes...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (
        echo Package installation failed.
        pause
        exit /b 1
    )
    echo [3/3] Installing Chromium...
    ".venv\Scripts\python.exe" -m playwright install chromium || (
        echo Chromium installation failed.
        pause
        exit /b 1
    )
    copy /y requirements.txt ".venv\installed.txt" >nul
)

echo Opening the dashboard. Close this window to stop it.
".venv\Scripts\python.exe" -m streamlit run dashboard.py
pause
