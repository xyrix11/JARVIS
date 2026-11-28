@echo off
cd /d "%~dp0"
python -m pip install -r backend\requirements.txt && call npm install && call npm run tauri dev
pause
