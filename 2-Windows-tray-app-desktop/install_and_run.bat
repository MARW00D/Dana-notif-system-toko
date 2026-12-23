@echo off
cd /d "%~dp0"

if not exist "config.json" (
    copy "config.example.json" "config.json" >nul
    echo.
    echo [!] File config.json baru dibuat dari config.example.json.
    echo     Silakan isi server_url dan api_key terlebih dahulu, lalu jalankan ulang script ini.
    echo.
    notepad "config.json"
    exit /b 0
)

if not exist ".venv" (
    echo [*] Membuat virtual environment Python...
    python -m venv .venv
)

echo [*] Memastikan dependensi terpasang...
.venv\Scripts\pip.exe install -q -r requirements.txt

echo [*] Menjalankan QRIS Speaker di System Tray (pojok kanan bawah)...
start "" ".venv\Scripts\pythonw.exe" "tray_speaker.py"
exit /b 0
