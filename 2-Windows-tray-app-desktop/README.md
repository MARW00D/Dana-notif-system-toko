# 2. App Desktop — QRIS Speaker (Windows System Tray)

Folder ini berisi aplikasi ringan **System Tray Windows** untuk Laptop Kasir. Cukup salin seluruh folder `2-app-desktop` ini ke Laptop Kasir Windows kamu.

## Isi Folder
- `tray_speaker.py` — Aplikasi utama System Tray (indikator warna, suara instan, popup Windows Toast, Replay & Test Suara)
- `config.json` — Konfigurasi alamat server (`server_url`) dan `api_key`
- `install_and_run.bat` — Menyiapkan `.venv`, install dependensi, dan menjalankan aplikasi di System Tray
- `install_autostart.bat` — Memasang auto-start agar aplikasi otomatis aktif saat Windows menyala
- `build_exe.bat` — *(Opsional)* Compile menjadi satu file `QrisSpeakerTray.exe`
- `requirements.txt` — Daftar paket Python (`websockets`, `pystray`, `Pillow`)
- `audio_cache/` — Cache lokal klip suara agar berbunyi instan tanpa delay

---

## Cara Setup & Menjalankan

1. Pastikan Python 3 sudah terpasang di Laptop Kasir Windows.
2. Buka dan periksa `config.json`, pastikan `server_url` dan `api_key` sesuai dengan Server Docker kamu:
   ```json
   {
     "server_url": "https://qris.domainkamu.com",
     "api_key": "(**GANTI_INI_DENGAN_KEY_TOKENMU**)",
     "client_name": "Laptop-Kasir",
     "volume": 100,
     "show_toast": true,
     "start_muted": false,
     "verify_ssl": true
   }
   ```
3. Klik dua kali **`install_and_run.bat`**.
   > **Tips:** Jika folder ini baru saja dipindahkan dari lokasi/laptop lain dan muncul error terkait `.venv` atau `pip.exe`, cukup hapus folder `.venv` lalu klik dua kali **`install_and_run.bat`** lagi (folder `.venv` akan dibuat ulang otomatis).
4. *(Opsional)* Klik dua kali **`install_autostart.bat`** agar QRIS Speaker otomatis aktif setiap Laptop Kasir dinyalakan.
5. *(Opsional)* Jalankan **`build_exe.bat`** jika ingin menjadikannya file `QrisSpeakerTray.exe` (taruh `config.json` di folder yang sama dengan file `.exe`).
