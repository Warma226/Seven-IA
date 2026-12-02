@echo off
setlocal
cd /d "%~dp0"
echo === Installation de SEPT INTELLIGENCE ===

where python >nul 2>nul
if errorlevel 1 (
  echo Python est introuvable. Installez Python 3.11 ou plus recent depuis https://www.python.org/downloads/
  echo en cochant "Add python.exe to PATH", puis relancez ce script.
  pause
  exit /b 1
)

if not exist .venv (
  echo Creation de l'environnement virtuel...
  python -m venv .venv || goto :err
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :err

if not exist .env (
  copy .env.example .env >nul
  for /f %%i in ('python -c "import secrets;print(secrets.token_urlsafe(24))"') do set TOKEN=%%i
  powershell -NoProfile -Command "(Get-Content .env) -replace 'ADMIN_TOKEN=changez-moi','ADMIN_TOKEN=%TOKEN%' | Set-Content .env"
  echo Fichier .env cree. Jeton administrateur : %TOKEN%
  echo (il est enregistre dans le fichier .env)
)
if not exist config\connector.json copy config\connector.example.json config\connector.json >nul
if not exist data mkdir data

echo Verification des calculs...
python -m pytest -q || echo ATTENTION : certains tests ont echoue.

echo.
echo Installation terminee. Lancez start_windows.bat puis ouvrez http://127.0.0.1:8000
pause
exit /b 0

:err
echo Erreur pendant l'installation.
pause
exit /b 1
