@echo off
setlocal
cd /d "%~dp0..\frontend"
if not exist node_modules ( call ..\setup\install_frontend.bat || exit /b 1 )
call npm run build || exit /b 1
echo [formmark] built frontend\dist
exit /b 0
