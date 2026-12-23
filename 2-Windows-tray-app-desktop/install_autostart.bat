@echo off
cd /d "%~dp0"

set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "VBS_PATH=%STARTUP_DIR%\QrisSpeakerTray.vbs"
set "PYTHONW=%~dp0.venv\Scripts\pythonw.exe"
set "SCRIPT=%~dp0tray_speaker.py"

if not exist "%PYTHONW%" (
    echo [!] Jalankan install_and_run.bat minimal sekali dulu agar .venv terbentuk!
    pause
    exit /b 1
)

(
    echo Set WshShell = CreateObject("WScript.Shell"^)
    echo WshShell.CurrentDirectory = "%~dp0"
    echo WshShell.Run """%PYTHONW%"" ""%SCRIPT%""", 0, False
) > "%VBS_PATH%"

echo [OK] Auto-start berhasil dipasang di:
echo      %VBS_PATH%
echo.
echo QRIS Speaker sekarang akan otomatis aktif di System Tray setiap laptop kasir dinyalakan!
pause
