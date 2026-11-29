@echo off
rem Builds Svitlo.exe (no console window, tray icon included).
cd /d "%~dp0.."
echo Installing packages (pyinstaller, pystray, pillow)...
python -m pip install --upgrade pyinstaller pystray pillow
if errorlevel 1 goto fail
echo Building Svitlo.exe ...
python -m PyInstaller --noconsole --onefile --name Svitlo --distpath . --workpath tools\build --specpath tools\build Svitlo.pyw
if errorlevel 1 goto fail
echo.
echo Done. Svitlo.exe is in the Svitlo folder. Settings are kept in the data folder next to it.
pause
exit /b 0
:fail
echo.
echo Build failed - see the error above.
pause
exit /b 1
