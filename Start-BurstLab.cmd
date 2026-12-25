@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "desktop.py"
) else if exist "%USERPROFILE%\AppData\Local\Python\pythoncore-3.14-64\pythonw.exe" (
    start "" "%USERPROFILE%\AppData\Local\Python\pythoncore-3.14-64\pythonw.exe" "desktop.py"
) else (
    py desktop.py
    if errorlevel 1 pause
)
