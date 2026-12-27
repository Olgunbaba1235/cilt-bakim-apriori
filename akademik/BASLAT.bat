@echo off
setlocal
cd /d "%~dp0"
if not exist "akademik\merkez.py" cd ..
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto check
if exist "..\.venv\Scripts\python.exe" (
 set "PY=..\.venv\Scripts\python.exe"
 goto check
)
py -3.13 -m venv .venv || goto fail
:check
"%PY%" -c "import sklearn,streamlit,pandas;assert streamlit.__version__=='1.68.0'" >nul 2>&1
if not errorlevel 1 goto run
if "%PY%"=="..\.venv\Scripts\python.exe" (
 py -3.13 -m venv .venv || goto fail
 set "PY=.venv\Scripts\python.exe"
)
"%PY%" -m pip install -r requirements.txt || goto fail
:run
"%PY%" -m streamlit run akademik\merkez.py --server.address=127.0.0.1 --server.port=18745 --server.headless=false --browser.serverAddress=localhost --browser.gatherUsageStats=false
if not errorlevel 1 exit /b 0
:fail
echo Python 3.13 ve ilk kurulum icin internet baglantisini kontrol edin.
pause
exit /b 1