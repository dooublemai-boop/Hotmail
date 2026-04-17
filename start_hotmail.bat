@echo off
setlocal
cd /d "%~dp0"

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0start_hotmail.pyw"
    exit /b
)

where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "%~dp0start_hotmail.pyw"
    exit /b
)

where py >nul 2>nul
if %errorlevel%==0 (
    start "" py "%~dp0start_hotmail.pyw"
    exit /b
)

start "" python "%~dp0start_hotmail.pyw"
