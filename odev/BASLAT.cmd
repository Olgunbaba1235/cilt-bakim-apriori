@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  python -m venv .venv || py -3.13 -m venv .venv || goto fail
)
if not exist ".venv\kuruldu" (
  if exist "wheels" (
    "%PY%" -m pip install --no-index --find-links wheels -r requirements.txt || goto fail
  ) else (
    "%PY%" -m pip install -r requirements.txt || goto fail
  )
  type nul > ".venv\kuruldu"
)
"%PY%" -m streamlit run app.py --server.headless=false --browser.serverAddress=127.0.0.1
if errorlevel 1 goto fail
exit /b 0
:fail
echo Python 3.13 ve kurulum dosyalarini kontrol edin. 8654 portu dolu olabilir.
pause
exit /b 1
