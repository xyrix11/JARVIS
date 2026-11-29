@echo off
setlocal
cd /d "%~dp0"
echo === JARVIS one-click build ===

where node >nul 2>nul || (echo Node.js is missing. Install it from https://nodejs.org then re-run. & pause & exit /b 1)
where cargo >nul 2>nul || (echo Rust is missing. Install it from https://rustup.rs then re-run. & pause & exit /b 1)
where python >nul 2>nul || (echo Python is missing. Install it from https://python.org ^(tick "Add to PATH"^) then re-run. & pause & exit /b 1)

echo [1/4] Python dependencies...
python -m pip install -r backend\requirements.txt pyinstaller || goto :fail

echo [2/4] Packaging the backend...
python -m PyInstaller --noconfirm --onefile --name jarvis-backend --collect-all ddgs --hidden-import keyring.backends.Windows backend\main.py || goto :fail
copy /y dist\jarvis-backend.exe src-tauri\bin\ >nul || goto :fail

echo Downloading tunnel helper...
curl -L -o src-tauri\bin\cloudflared.exe https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe || goto :fail

echo [3/4] Frontend dependencies...
call npm install || goto :fail

echo [4/4] Building the desktop app (first Rust build takes several minutes)...
call npm run tauri build || goto :fail

echo.
echo Done. Your installer is in:
echo   src-tauri\target\release\bundle\nsis\
start "" "src-tauri\target\release\bundle\nsis"
pause
exit /b 0

:fail
echo.
echo Build failed - see the messages above.
pause
exit /b 1
