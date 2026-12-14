@echo off
setlocal
cd /d "%~dp0.."
where cargo >nul 2>nul || ( echo [formmark] Rust not found, run formmark.bat install-desktop & exit /b 1 )
if not exist frontend\node_modules\.bin\tauri.cmd ( echo [formmark] the Tauri command line is missing, run formmark.bat install-desktop & exit /b 1 )
if not exist src-tauri\engine\formmark-engine.exe ( call setup\freeze_backend.bat || exit /b 1 )
call frontend\node_modules\.bin\tauri.cmd dev %*
exit /b %ERRORLEVEL%
