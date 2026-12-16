@echo off
setlocal
cd /d "%~dp0.."
set "ROOT=%cd%"
if not exist backend\venv\Scripts\activate.bat ( echo [formmark] engine venv missing, run formmark.bat install & exit /b 1 )
call backend\venv\Scripts\activate.bat
python -c "import PyInstaller" >nul 2>nul || ( echo [formmark] PyInstaller missing, run formmark.bat install-desktop & exit /b 1 )
if not exist frontend\dist\index.html ( call setup\build_frontend.bat || exit /b 1 )
cd backend
set "EXTRA="
python -c "import winpty" >nul 2>nul && set "EXTRA=--hidden-import winpty --collect-binaries winpty"
if exist "%ROOT%\backend\app\data" set EXTRA=%EXTRA% --add-data "%ROOT%\backend\app\data;app\data"
if exist build\pyinstaller rmdir /s /q build\pyinstaller
if exist dist-engine rmdir /s /q dist-engine
set "PYTHONPATH=%ROOT%\backend;%PYTHONPATH%"
pyinstaller --noconfirm --clean --onedir --name formmark-engine --distpath dist-engine --workpath build\pyinstaller --specpath build\pyinstaller --add-data "%ROOT%\frontend\dist;frontend_dist" --add-data "%ROOT%\skills;skills" --add-data "%ROOT%\backend\app\library\corpus;app\library\corpus" --add-data "%ROOT%\assets\demo;demo" --paths "%ROOT%\backend" --collect-submodules app --collect-submodules uvicorn --collect-submodules fontTools --collect-data glyphsLib --collect-submodules glyphsLib --collect-submodules pathops --collect-submodules ufo2ft --collect-all cffsubr --collect-submodules afdko.otfautohint --collect-submodules PIL --collect-submodules keyring --copy-metadata keyring %EXTRA% "%ROOT%\backend\formmark_engine.py" || exit /b 1
if exist "%ROOT%\src-tauri\engine" rmdir /s /q "%ROOT%\src-tauri\engine"
xcopy /e /i /y /q dist-engine\formmark-engine "%ROOT%\src-tauri\engine" >nul || exit /b 1
"%ROOT%\src-tauri\engine\formmark-engine.exe" --selfcheck || exit /b 1
echo [formmark] engine folder ready: %ROOT%\src-tauri\engine
exit /b 0
