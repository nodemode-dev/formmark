@echo off
setlocal
cd /d "%~dp0"
if not exist venv\Scripts\activate.bat ( echo [formmark] backend venv missing, run formmark.bat install & exit /b 1 )
call venv\Scripts\activate.bat
if not defined FORMMARK_HOST set "FORMMARK_HOST=127.0.0.1"
if not defined FORMMARK_PORT set "FORMMARK_PORT=8430"
if "%FORMMARK_PORT%"=="5430" goto :clash
if "%FORMMARK_PORT%"=="5431" goto :clash
python -c "import socket; socket.socket().bind(('127.0.0.1', int('%FORMMARK_PORT%')))" 2>nul || goto :taken
set "WATCH="
if "%FORMMARK_RELOAD%"=="1" set "WATCH=--reload --reload-dir app"
if /i "%~1"=="--reload" set "WATCH=--reload --reload-dir app"
uvicorn app.main:app %WATCH% --host %FORMMARK_HOST% --port %FORMMARK_PORT%
exit /b %ERRORLEVEL%
:clash
echo [formmark] error: FORMMARK_PORT is %FORMMARK_PORT%, a port the window takes: 5430 for the window, 5431 for its preview. Unset FORMMARK_PORT to use 8430, or set it to another free port.
exit /b 1
:taken
echo [formmark] error: port %FORMMARK_PORT%, the engine's, is taken by another program or is not a port number. Stop that program, or set FORMMARK_PORT to a free port.
exit /b 1
