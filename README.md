# QRIS Speaker (trigger Mobile Notification → Homeserver Docker → Laptop Kasir System Tray)

Sistem notifikasi suara QRIS masuk (*DIY Soundbox*) dengan arsitektur lintas jaringan:

| **`Workflow app/`** | 

### Workflow App

```text
[HP Android + DANA + Install app "MacroDroid" untuk trigger notif]
       │  HTTPS POST /notify (X-API-Key)
       ▼
[Homeserver Docker: FastAPI + SQLite + Offline Audio Pack]
       │  WebSocket Secure (WSS) + Ping/Pong Keepalive
       ▼
[Laptop Kasir Windows: System Tray Agent + Local Audio Cache]
       └── Bunyi instan (5 ms delay -> tergantung seberapa cepat notif dana muncul) + Popup Windows Toast
```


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



```
<h4 align="center">Display GUI server di browser</h4>

![Tampilan aplikasi](Images/Qris%20Notif-1.png)

<h4 align="center">Display System Tray di desktop</h4>

![Tampilan aplikasi](Images/Qris%20Notif-2.png)

<h4 align="center">Display Setting MacroDroid</h4>

![Tampilan aplikasi](Images/Image-phoneall.png)

<h2 align="center">Cara pakai cukup download semua resource di repo ini dan ikuti tutorialnya</h2>

