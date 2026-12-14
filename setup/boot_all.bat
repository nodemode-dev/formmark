@echo off
setlocal
cd /d "%~dp0.."
if not defined FORMMARK_PORT set "FORMMARK_PORT=8440"
if "%FORMMARK_PORT%"=="5440" goto :clash
if "%FORMMARK_PORT%"=="5441" goto :clash
for /f %%i in ('powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"') do set "FORMMARK_WINDOW_CLAIM=%%i"
start "FormMark engine" cmd /k "cd /d %cd% && setup\boot_backend.bat"
set "CLAIM_SHOWN=%FORMMARK_WINDOW_CLAIM%"
set "FORMMARK_WINDOW_CLAIM="
start "FormMark frontend" cmd /k "cd /d %cd% && setup\boot_frontend.bat"
echo [formmark] open the window at http://localhost:5440/#claim=%CLAIM_SHOWN% (once; it keeps its key on reload) and engine http://127.0.0.1:%FORMMARK_PORT%
exit /b 0
:clash
echo [formmark] error: FORMMARK_PORT is %FORMMARK_PORT%, a port the window takes: 5440 for the window, 5441 for its preview. Unset FORMMARK_PORT to use 8440, or set it to another free port.
exit /b 1
