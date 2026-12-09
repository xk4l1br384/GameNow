@echo off
rem Builds dist\GameNow.exe (single file, no console window).
rem Run from the GameNow folder on a Windows PC with Python 3.10+ installed.

py -m pip install --require-hashes -r requirements-lock.txt || goto :error

py -m PyInstaller --noconsole --onefile --clean --noconfirm --noupx ^
  --name GameNowSupervisor --distpath supervisor-dist --workpath build-supervisor ^
  --exclude-module tkinter --exclude-module webview --exclude-module psutil ^
  GameNowSupervisor.pyw || goto :error

powershell -NoProfile -ExecutionPolicy Bypass -File tools\fetch_sdl.ps1 || goto :error

py -m PyInstaller --noconsole --onefile --clean --noconfirm --noupx ^
  --name GameNow ^
  --exclude-module tkinter ^
  --add-data "gamenow\make_icon.ps1;gamenow" ^
  --add-data "gamenow\web;gamenow\web" ^
  --add-data "supervisor-dist\GameNowSupervisor.exe;." ^
  --add-binary "vendor\SDL3.dll;." ^
  --add-data "vendor\SDL3-LICENSE.txt;." ^
  GameNow.pyw || goto :error

echo.
echo Build finished: %CD%\dist\GameNow.exe
echo Copy that file anywhere permanent, run it once, then turn on "Start with Windows".
goto :eof

:error
echo.
echo Build FAILED. See the messages above.
exit /b 1
