@echo off
setlocal
cd /d "%~dp0..\backend"
if not exist venv\Scripts\activate.bat ( echo [formmark] engine venv missing, run formmark.bat install & exit /b 1 )
call venv\Scripts\activate.bat
if exist requirements_desktop.txt ( pip install -r requirements_desktop.txt || exit /b 1 ) else ( pip install pyinstaller==6.22.3 || exit /b 1 )
where cargo >nul 2>nul || ( echo [formmark] Rust is not installed, get it from https://rustup.rs & exit /b 1 )
if not exist ..\frontend\node_modules\.bin\tauri.cmd ( call ..\setup\install_frontend.bat || exit /b 1 )
echo [formmark] desktop toolchain ready
exit /b 0
