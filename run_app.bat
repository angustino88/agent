@echo off
setlocal
set "LABMANGO_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%LABMANGO_PYTHON%" (
    echo Run setup_venv.py with Python 3.14 first. 1>&2
    exit /b 1
)
"%LABMANGO_PYTHON%" "%~dp0src\main.py" %*
exit /b %ERRORLEVEL%
