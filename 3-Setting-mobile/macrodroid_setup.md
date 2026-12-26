# Panduan Setting MacroDroid di Android (Tested in Android 9)

Panduan ini menghubungkan notifikasi **DANA** di Android ke **Homeserver Docker** kamu (baik lewat domain HTTPS/Cloudflare Tunnel maupun IP lokal/Tailscale).

---

## Langkah 1: Persiapan Izin & Anti-Sleep di Android (ColorOS / Realme UI)
1. Install **MacroDroid** dari Google Play Store.
2. Buka MacroDroid → izinkan **Akses Notifikasi (Notification Access)** saat diminta (atau lewat *Pengaturan → Keamanan / Privasi → Akses Notifikasi → aktifkan MacroDroid*).
3. Supaya sistem Android tidak mematikan MacroDroid & DANA saat layar mati:
   - Buka *Pengaturan → Manajemen Aplikasi → **MacroDroid***:
     - **Penggunaan Baterai** → aktifkan **Izinkan Aktivitas Latar Belakang (Allow Background Activity)** & **Izinkan Mulai Otomatis (Allow Auto Startup)**.
   - Ulangi langkah yang sama untuk aplikasi **DANA**.
   - Buka tampilan *Recent Apps* (tombol kotak/swipe), lalu **Lock (Gembok)** aplikasi MacroDroid.

---

## Langkah 2: Buat 1 Macro Pengirim Notifikasi DANA
1. Buka MacroDroid → ketuk **Add Macro (+)**.
2. Beri nama Macro: `QRIS DANA ke Server`.

### A. Atur Trigger (Pemicu)
1. Ketuk tanda **+** di kotak merah **Triggers**.
2. Pilih **Device Events** → **Notification** → **Notification Received**.
3. Pilih **Select Application(s)** → centang **DANA** (dan **DANA Bisnis** jika terpisah).
4. Bagian *Text Content*: pilih **Any** dulu (agar semua notif DANA terkirim ke server — server sudah punya filter anti-promo & tab *Raw Notifikasi* untuk debug).
5. Ketuk **OK**.

### B. Atur Action (Aksi)
1. Ketuk tanda **+** di kotak biru **Actions**.
2. Pilih **Web Interactions** → **HTTP Request**.
3. Isi pengaturannya:
   - **Request Method:** `POST`
   - **URL:**
     ```text
     https://qris.domainkamu.com/notify (Ganti ini dengan link Domainmu)
     ```
     *(Ganti dengan alamat homeserver kamu, misal `http://192.168.1.50:8765/notify` atau domain Cloudflare Tunnel/Tailscale)*
   - Centang **Block next actions until complete** (opsional).
   - Buka tab **Header Parameters** → tambah header baru:
     - **Name:** `X-API-Key`
     - **Value:** `<isi API_KEY sesuai .env di Docker>`
   - Buka tab **Content Body**:
     - **Content Type:** `application/json`
     - **Body Text:**
       ```json
       {"title": "{not_title}", "text": "{notification}", "app": "{not_app_package}"}
       ```
       *(Catatan: gunakan `{notification}` — bukan `{not_text}` — atau tekan tombol **`...` (Magic Text)** di MacroDroid lalu pilih **Notification text**).*
4. Ketuk **OK**, lalu simpan Macro (ikon centang/simpan).

---

## Langkah 3: Tes Notifikasi Asli!
1. Pastikan **Server Docker** sudah jalan dan **Laptop Kasir (`tray_speaker.py`)** sudah berstatus **Terhubung** (titik hijau di System Tray).
2. Coba transfer / bayar **Rp 100 atau Rp 1.000** ke QRIS DANA kamu dari HP/e-wallet lain.
3. Dalam 1–2 detik, Laptop Kasir akan langsung berbunyi!
4. Jika belum bunyi, buka **Web Dashboard** → tab **Raw Notifikasi DANA (Debug)**:
   - Di situ akan terlihat persis teks judul & isi notifikasi DANA yang masuk serta alasan jika terfilter.
   - Kalau format kalimat DANA kamu berbeda, cukup tambahkan kata kuncinya di `app/parser.py` (`INCOMING_KEYWORDS`).
