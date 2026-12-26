# 3. Panduan Setup Mobile (tested on Android / Realme 5 + MacroDroid lasted)

Folder ini berisi tata cara pengaturan di HP Android penerima notifikasi **DANA** agar setiap pembayaran QRIS masuk otomatis diteruskan ke Server Docker.

## File Panduan
- [`macrodroid_setup.md`](macrodroid_setup.md) — Panduan lengkap langkah demi langkah:
  1. Izin akses notifikasi & pengaturan anti-sleep baterai di Realme 5 (ColorOS / Realme UI)
  2. Pembuatan Macro `QRIS DANA ke Server` (Trigger notifikasi DANA → Action HTTP POST JSON dengan header `X-API-Key`)
  3. Cara tes notifikasi asli dan cek debug di Web Dashboard

## Ringkasan Pengaturan HTTP Request (MacroDroid)
- **Method:** `POST`
- **URL:** `https://<domain-atau-ip-server>/notify`
- **Header:** `X-API-Key: <isi API_KEY sesuai .env di Docker>`
- **Content Type:** `application/json`
- **Body Text:**
  ```json
  {"title": "{not_title}", "text": "{notification}", "app": "{not_app_package}"}
  ```
