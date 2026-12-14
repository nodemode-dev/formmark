@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0.."
if not exist backend\venv\Scripts\python.exe ( echo [formmark] error: engine venv missing, run formmark.bat install 1>&2 & exit /b 1 )
"backend\venv\Scripts\python.exe" setup\agents.py %*
exit /b %ERRORLEVEL%
