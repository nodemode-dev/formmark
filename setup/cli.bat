@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0..\backend"
if not exist venv\Scripts\python.exe ( echo [formmark] engine venv missing, run formmark.bat install 1>&2 & exit /b 1 )
"venv\Scripts\python.exe" formmark_engine.py cli %*
exit /b %ERRORLEVEL%
