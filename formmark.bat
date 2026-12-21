@echo off
setlocal EnableExtensions DisableDelayedExpansion
if not defined FORMMARK_CALLER_DIR set "FORMMARK_CALLER_DIR=%CD%"
cd /d "%~dp0"
set "CMD=%~1"
if /i "%CMD%"=="claude" goto :arm
if /i "%CMD%"=="codex" goto :arm
if /i "%CMD%"=="cursor" goto :arm
if /i "%CMD%"=="antigravity" goto :arm
if /i "%CMD%"=="grok" goto :arm
if /i "%CMD%"=="cli" goto :to_engine
if /i "%CMD%"=="mcp" goto :to_engine
if /i "%CMD%"=="--mcp" goto :to_engine
if /i "%CMD%"=="run" if /i "%~2"=="mcp" goto :to_engine
if /i "%CMD%"=="script" goto :to_engine
if /i "%CMD%"=="agents" goto :to_agents
set "ARG=%~2"
if "%CMD%"=="" set "CMD=boot"
if /i "%CMD%"=="boot" ( call setup\boot_all.bat & goto :done )
if /i "%CMD%"=="dev" ( call setup\boot_all.bat & goto :done )
if /i "%CMD%"=="install" ( call setup\install_all.bat %2 %3 %4 %5 %6 %7 %8 %9 & goto :done )
if /i "%CMD%"=="install-desktop" ( call setup\install_desktop.bat & goto :done )
if /i "%CMD%"=="backend" ( call setup\boot_backend.bat & goto :done )
if /i "%CMD%"=="frontend" ( call setup\boot_frontend.bat & goto :done )
if /i "%CMD%"=="build" ( call setup\build_frontend.bat & goto :done )
if /i "%CMD%"=="serve" ( call setup\serve.bat & goto :done )
if /i "%CMD%"=="freeze" ( call setup\freeze_backend.bat & goto :done )
if /i "%CMD%"=="desktop" (
  if /i "%ARG%"=="build" ( call setup\desktop_build.bat %3 %4 %5 %6 %7 %8 %9 ) else ( call setup\desktop_dev.bat %3 %4 %5 %6 %7 %8 %9 )
  goto :done
)
if /i "%CMD%"=="doctor" ( call setup\doctor.bat & goto :done )
if /i "%CMD%"=="clean" ( call setup\clean.bat %ARG% & goto :done )
if /i "%CMD%"=="version" ( call :version & goto :done )
if /i "%CMD%"=="--version" ( call :version & goto :done )
if /i "%CMD%"=="help" ( call :usage & exit /b 0 )
echo [formmark] unknown command: %CMD%
call :usage
exit /b 2
:done
exit /b %ERRORLEVEL%
:arm
if not exist "backend\venv\Scripts\python.exe" ( echo [formmark] error: engine venv missing, run formmark.bat install 1>&2 & exit /b 1 )
"backend\venv\Scripts\python.exe" setup\agent_launch.py %*
exit /b %ERRORLEVEL%
:to_engine
if not exist "backend\venv\Scripts\python.exe" ( echo [formmark] error: engine venv missing, run formmark.bat install 1>&2 & exit /b 1 )
"backend\venv\Scripts\python.exe" backend\formmark_engine.py %*
exit /b %ERRORLEVEL%
:to_agents
if not exist "backend\venv\Scripts\python.exe" ( echo [formmark] error: engine venv missing, run formmark.bat install 1>&2 & exit /b 1 )
"backend\venv\Scripts\python.exe" setup\agents.py %*
exit /b %ERRORLEVEL%
:version
for /f "tokens=2 delims='" %%v in ('findstr /b /c:"export const VERSION" frontend\src\version.ts') do echo FormMark %%v
exit /b 0
:usage
echo formmark.bat [command]
echo   boot ^| install [--lite] ^| install-desktop ^| backend ^| frontend ^| build ^| serve ^| freeze
echo   desktop dev ^| desktop build [--config file] ^| doctor ^| run mcp [--check] ^| cli [command] ^| script file.py --project path ^| agents sync^|check^|status^|install [--dry-run] ^| claude^|codex^|cursor^|antigravity^|grok [--print-config] ^| clean [--all] ^| version ^| help
exit /b 0
