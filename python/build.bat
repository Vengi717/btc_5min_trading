@echo off
REM Build standalone app for another PC (no Python needed there).
REM Run this on your dev machine, then copy the dist folder to the other computer.

cd /d "%~dp0"

echo Installing PyInstaller if needed...
pip install pyinstaller

echo Building...
pyinstaller --noconfirm btc5min.spec

if not exist "dist\btc5min\btc5min.exe" (
  echo Build failed.
  pause
  exit /b 1
)

REM Copy .env example and run instructions (do not copy .env - it has secrets)
if exist .env.example copy .env.example dist\btc5min\.env.example
copy HOW_TO_RUN.txt dist\btc5min\

echo.
echo Done. Copy the folder   dist\btc5min   to the other computer.
echo On that PC: create .env with PRIVATE_KEY=... if using live trading, then run btc5min.exe
echo.
pause
