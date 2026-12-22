# QRIS Speaker (trigger Mobile Notification → Homeserver Docker → Laptop Kasir System Tray)

Sistem notifikasi suara QRIS masuk (*DIY Soundbox*) dengan arsitektur lintas jaringan:

| **`Workflow app/`** | 

[HP Android + DANA + Install app "MacroDroid" untuk trigger notif]
       │  HTTPS POST /notify (X-API-Key)
       ▼
[Homeserver Docker: FastAPI + SQLite + Offline Audio Pack]
       │  WebSocket Secure (WSS) + Ping/Pong Keepalive
       ▼
[Laptop Kasir Windows: System Tray Agent + Local Audio Cache]
       └── Bunyi instan (5 ms delay -> tergantung seberapa cepat notif dana muncul) + Popup Windows Toast


Display GUI server in desktop
![Tampilan aplikasi] (https://github.com/MARW00D/Dana-notif-system-toko/blob/d9dd4ee6267fab1d66d217229e1853b2ef921b35/Images/Qris%20Notif-1.png)

```

---

# Pembagian Folder

Proyek ini sudah dipisahkan menjadi 3 folder sesuai perangkat masing-masing agar mudah disalin/di-deploy:

INTRUKSI

| **`1-server-docker/`** | 
Server utama (Docker, FastAPI, SQLite, Web Dashboard, Audio Pack) 
Salin seluruh isi folder ini ke Homeserver Docker, lalu jalankan `docker compose up -d --build`. 
Lihat `1-server-docker/README.md` & `1-server-docker/Docker_setup.md`.

| **`2-app-desktop/`** |
Aplikasi klien Windows System Tray untuk Laptop Kasir
Salin seluruh isi folder ini ke Laptop Kasir Windows, atur `config.json`, lalu jalankan `install_and_run.bat`.
Lihat `2-app-desktop/README.md`.

| **`3-panduan-mobile/`** |
Tata cara setup di HP Android (Handphone support app DANA + app MacroDroid). Tidak ada file program yang perlu di-deploy
cukup ikuti panduan di `3-panduan-mobile/macrodroid_setup.md`. 




