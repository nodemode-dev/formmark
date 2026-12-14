@echo off
setlocal
cd /d "%~dp0.."
if not exist frontend\dist\index.html ( call setup\build_frontend.bat || exit /b 1 )
set "FORMMARK_DIST=%cd%\frontend\dist"
cd backend
if not exist venv\Scripts\activate.bat ( echo [formmark] engine venv missing, run formmark.bat install & exit /b 1 )
call venv\Scripts\activate.bat
if not defined FORMMARK_PORT set "FORMMARK_PORT=8430"
python -c "import socket; socket.socket().bind(('127.0.0.1', int('%FORMMARK_PORT%')))" 2>nul || goto :taken
for /f %%i in ('python -c "import secrets; print(secrets.token_hex(24))"') do set "FORMMARK_WINDOW_CLAIM=%%i"
echo [formmark] open the window at http://127.0.0.1:%FORMMARK_PORT%/#claim=%FORMMARK_WINDOW_CLAIM% (once; it keeps its key on reload)
python -m uvicorn app.main:app --host 127.0.0.1 --port %FORMMARK_PORT%
exit /b %ERRORLEVEL%
:taken
echo [formmark] error: port %FORMMARK_PORT%, the engine's, is taken by another program or is not a port number. Stop that program, or set FORMMARK_PORT to a free port.
exit /b 1
