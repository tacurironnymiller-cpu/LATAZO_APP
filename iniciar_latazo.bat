
@echo off
cd /d "%~dp0"

start "Servidor LATAZO" cmd /k ""%~dp0venv\Scripts\python.exe" "%~dp0app.py""

timeout /t 3 /nobreak >nul

start "" "http://127.0.0.1:5000/"

exit
