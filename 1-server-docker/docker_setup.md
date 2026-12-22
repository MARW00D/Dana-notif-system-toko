# Tutorial Menjalankan QRIS Speaker di Doker ecosistem

Panduan lengkap menjalankan server Docker **QRIS Speaker** di Docker ecosistem serta menghubungkannya lintas jaringan ke **Laptop Kasir** dan **Mobile phone**.

---

## Langkah 1: Upload File Project ke Docker Ecosistem
1. Buka Web UI **Docker Ecosistem** → buka aplikasi **Files**.
2. Masuk ke folder `/DATA/AppData` (atau lokasi *App data* di storage pool kamu).
3. Buat folder baru bernama **`qris-speaker`**.
4. Upload isi folder **`1-server-docker`** dari komputer kamu ke `/DATA/AppData/qris-speaker/`.
   - Kamu juga bisa copy lewat File Explorer Windows (SMB) ke `\\<IP-Docker Ecosistem>\Docker Ecosistem-HD\AppData\qris-speaker`.
   - Folder `2-app-desktop/` tidak perlu diupload ke Docker Ecosistem (folder itu untuk Laptop Kasir).

---

## Langkah 2: Buat File `.env`
Di dalam `/DATA/AppData/qris-speaker/`:
1. Salin `.env.example` menjadi `.env`.
2. Edit `.env` dan ubah `API_KEY` menjadi token rahasia pilihan kamu:
   ```env
   API_KEY=(**GANTI_INI_DENGAN_KEY_TOKENMU**)
   PORT=8765
   TIMEZONE=Asia/Jakarta
   TTS_VOICE=id-ID-GadisNeural
   TTS_RATE=+5%
   DEDUP_WINDOW_SECONDS=15
   STRICT_DANA_PACKAGE=false
   DANA_PACKAGES=id.dana,id.dana.business
   ```

---

## Langkah 3: Build & Jalankan di Docker Ecosistem (via SSH / Web Terminal)
1. Di Web UI Docker Ecosistem: buka **Settings → General → Developer Mode** → aktifkan **SSH Access** (atau langsung klik **Web Terminal** di halaman tersebut).
2. Jalankan perintah berikut:
   ```bash
   sudo -i
   mkdir -p /var/lib/docker/.docker
   export DOCKER_CONFIG=/var/lib/docker/.docker
   cd /DATA/AppData/qris-speaker
   docker compose up -d --build
   ```
   > **Kenapa perlu `export DOCKER_CONFIG`?** Sistem root Docker Ecosistem bersifat *read-only*, jadi baris ini mencegah error `mkdir /root/.docker: read-only file system`.

3. Cek log untuk memastikan server hidup dan 21 klip suara Bahasa Indonesia selesai dibuat:
   ```bash
   docker logs -f qris-speaker
   ```
   Jika sudah muncul `All 21 offline soundbox clips ready`, tekan `Ctrl + C`.
4. Tes buka di browser (jaringan lokal dulu): `http://<IP-Docker Ecosistem>:8765` lalu masukkan `API_KEY`.

---

## (Opsional) Agar Tampil Sebagai Ikon App di Dashboard Docker Ecosistem
Jika ingin QRIS Speaker tampil di beranda Docker Ecosistem agar gampang di-restart/dilihat log-nya dari UI:
1. Hentikan compose sementara lalu build image dengan tag lokal:
   ```bash
   cd /DATA/AppData/qris-speaker
   docker compose down
   docker build -t qris-speaker:local .
   ```
2. Di Dashboard Docker Ecosistem, klik **+** → **Install a Customized App** → klik **Import** (ikon pojok kanan atas) → tempel YAML ini:
   ```yaml
   name: qris-speaker
   services:
     qris-speaker:
       image: qris-speaker:local
       container_name: qris-speaker
       restart: unless-stopped
       ports:
         - "8765:8765"
       environment:
         - API_KEY=(**GANTI_INI_DENGAN_KEY_TOKENMU**)
         - PORT=8765
         - TIMEZONE=Asia/Jakarta
         - TTS_VOICE=id-ID-GadisNeural
         - TTS_RATE=+5%
         - DEDUP_WINDOW_SECONDS=15
       volumes:
         - /DATA/AppData/qris-speaker/data:/app/data
         - /DATA/AppData/qris-speaker/audio:/app/audio
   x-casaos:
     title:
       en_us: QRIS Speaker
     port_map: "8765"
     scheme: http
   ```
3. Klik **Install** — sekarang QRIS Speaker muncul sebagai ikon di Dashboard Docker Ecosistem!

---

## Langkah 4: Hubungkan Lintas Jaringan (Docker Ecosistem ↔ Laptop Kasir & Androidmu)

Karena Docker Ecosistem dan Laptop Kasir berada di jaringan berbeda, pilih salah satu dari 2 cara paling mudah di Docker Ecosistem App Store:

### Opsi A: **Tailscale** *(Gratis 100%, Tanpa Perlu Beli Domain — Paling Praktis!)*
1. Di **Docker Ecosistem App Store**, install **Tailscale** → login akun Google/GitHub kamu.
2. Catat IP Tailscale Docker Ecosistem kamu (formatnya `100.x.y.z`, misal `100.88.12.34`).
3. Install **Tailscale** juga di **Laptop Kasir (Windows)** dan **Androidmu (Android)**, login dengan akun yang sama.
4. Gunakan alamat `http://100.88.12.34:8765` pada:
   - `2-app-desktop/config.json` di Laptop Kasir (`server_url`), dan
   - URL HTTP POST di MacroDroid Androidmu (`http://100.88.12.34:8765/notify`).

### Opsi B: **Cloudflare Tunnel (`cloudflared`)** *(Kalau Sudah Punya Domain)*
1. Di **Docker Ecosistem App Store**, install **Cloudflared**.
2. Buat Tunnel di Cloudflare Zero Trust → tempel token ke app Cloudflared Docker Ecosistem.
3. Tambahkan **Public Hostname**:
   - Subdomain: `qris.domainkamu.com`
   - Type: `HTTP`, URL: `<IP-LOKAL-Docker Ecosistem>:8765`
4. Gunakan `https://qris.domainkamu.com` di Laptop Kasir & MacroDroid (Cloudflare otomatis menyediakan HTTPS & WebSocket `wss://`).
