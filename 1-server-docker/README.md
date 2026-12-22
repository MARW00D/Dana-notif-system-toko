# 1. Server Docker — QRIS Speaker

Folder ini berisi seluruh file yang dibutuhkan untuk menjalankan **Server QRIS Speaker** di Homeserver / ZimaOS menggunakan Docker (termasuk Web Dashboard dan Audio Engine offline).

## Isi Folder
- `app/` — Backend FastAPI, parser notifikasi DANA, WebSocket manager, database SQLite, dan audio engine
- `web/` — Web Dashboard & Raw Debug Log
- `audio/` & `data/` — Volume data persisten untuk klip suara & database
- `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example`
- `docker_setup.md` — Panduan lengkap khusus pemasangan di server berbasis docker

---

## Cara Cepat Menjalankan di Docker

1. Salin seluruh folder `1-server-docker` ini ke homeserver kamu (misal ke `/DATA/AppData/qris-speaker`).
2. Buat file `.env` dari template:
   ```bash
   cp .env.example .env
   ```
3. Edit `.env` dan **wajib ganti `API_KEY`** dengan token rahasia yang panjang (samakan dengan `config.json` di App Desktop dan header `X-API-Key` di MacroDroid).
4. Jalankan Docker Compose:
   ```bash
   docker compose up -d --build
   ```
5. Cek log untuk memastikan klip suara Bahasa Indonesia selesai dibuat:
   ```bash
   docker logs -f qris-speaker
   ```
6. Ekspos port `8765` agar bisa diakses lintas jaringan (via **Cloudflare Tunnel**, **Tailscale**, atau **Reverse Proxy** dengan dukungan WebSocket aktif).
