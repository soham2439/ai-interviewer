@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import interviewer.api" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip --version >nul 2>&1
    if errorlevel 1 ".venv\Scripts\python.exe" -m ensurepip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
echo Open http://127.0.0.1:8100 after startup completes.
".venv\Scripts\python.exe" -m uvicorn interviewer.api:app --host 127.0.0.1 --port 8100
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. See README.md for installation instructions.
pause
exit /b 1
