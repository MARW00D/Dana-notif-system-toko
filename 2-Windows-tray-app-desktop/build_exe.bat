@echo off
cd /d "%~dp0"

if not exist ".venv" (
    python -m venv .venv
)

.venv\Scripts\pip.exe install -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller.exe --onefile --noconsole --name QrisSpeakerTray tray_speaker.py

echo.
echo [OK] Selesai! File EXE ada di: %~dp0dist\QrisSpeakerTray.exe
echo      Taruh config.json di folder yang sama dengan QrisSpeakerTray.exe saat dijalankan.
pause
