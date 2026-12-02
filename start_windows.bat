@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Lancez d'abord install_windows.bat
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
echo SEPT INTELLIGENCE demarre sur http://127.0.0.1:8000  (Ctrl+C pour arreter)
start "" http://127.0.0.1:8000
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
