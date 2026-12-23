"""
QRIS Speaker - Windows System Tray Agent (Opsi 2)
Berjalan ringan di System Tray Laptop Kasir, tersambung ke Homeserver Docker via WebSocket (WS/WSS),
menyimpan cache audio offline lokal, dan memutar suara QRIS masuk secara instan.
"""

import asyncio
import ctypes
import json
import logging
from pathlib import Path
import queue
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
import winsound

from PIL import Image, ImageDraw
import pystray
import websockets


APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
CACHE_DIR = APP_DIR / "audio_cache"
HASH_FILE = CACHE_DIR / ".hashes.json"
LOG_PATH = APP_DIR / "tray_speaker.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("qris.tray")


DEFAULT_CONFIG = {
    "server_url": "https://qris.domainkamu.com",
    "api_key": "ganti-api-key-rahasia-ini",
    "client_name": socket.gethostname() or "Laptop-Kasir",
    "volume": 100,
    "show_toast": True,
    "start_muted": False,
    "verify_ssl": True,
}


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(
            json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.warning(
            "config.json belum ada -> dibuat otomatis di %s. Silakan edit server_url & api_key!",
            CONFIG_PATH,
        )
        return dict(DEFAULT_CONFIG)

    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(raw)
        cfg["server_url"] = str(cfg["server_url"]).strip().rstrip("/")
        cfg["api_key"] = str(cfg["api_key"]).strip()
        cfg["volume"] = max(0, min(100, int(cfg.get("volume", 100))))
        return cfg
    except Exception as exc:
        logger.error("Gagal membaca config.json: %s", exc)
        return dict(DEFAULT_CONFIG)


def _ssl_context(verify_ssl: bool) -> ssl.SSLContext | None:
    if verify_ssl:
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class WindowsAudioPlayer:
    """Pemutar audio .wav dan .mp3 native Windows tanpa dependensi pygame/C++."""

    def __init__(self, volume_percent: int = 100) -> None:
        self.volume_percent = max(0, min(100, volume_percent))
        self._mci = ctypes.windll.winmm.mciSendStringW
        self._seq = 0

    def _mci_cmd(self, cmd: str) -> int:
        buf = ctypes.create_unicode_buffer(256)
        return int(self._mci(cmd, buf, 255, 0))

    def play_file(self, path: Path) -> None:
        if not path.exists():
            return
        ext = path.suffix.lower()
        if ext == ".wav":
            try:
                winsound.PlaySound(str(path), winsound.SND_FILENAME)
                return
            except Exception as exc:
                logger.warning("winsound gagal (%s), fallback MCI", exc)

        self._seq += 1
        alias = f"qris_{self._seq}"
        abs_path = str(path.resolve())
        media_type = "waveaudio" if ext == ".wav" else "mpegvideo"
        try:
            err = self._mci_cmd(f'open "{abs_path}" type {media_type} alias {alias}')
            if err != 0:
                err = self._mci_cmd(f'open "{abs_path}" alias {alias}')
            if err != 0:
                logger.warning("MCI open error %d untuk %s", err, abs_path)
                return

            vol_mci = int(self.volume_percent * 10)  # 0..1000
            self._mci_cmd(f"setaudio {alias} volume to {vol_mci}")
            self._mci_cmd(f"play {alias} wait")
        finally:
            self._mci_cmd(f"close {alias}")

    def play_sequence(self, paths: list[Path]) -> None:
        for p in paths:
            self.play_file(p)


class AudioCacheManager:
    """Sinkronisasi sekali unduh seluruh klip suara offline dari Homeserver Docker."""

    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _http_get(self, path: str, timeout: int = 15) -> bytes:
        url = f"{self.cfg['server_url']}{path}"
        req = urllib.request.Request(
            url,
            headers={
                "X-API-Key": self.cfg["api_key"],
                "User-Agent": "QRIS-Speaker-Tray/1.0",
            },
        )
        ctx = _ssl_context(self.cfg.get("verify_ssl", True))
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return resp.read()

    def _load_hashes(self) -> dict[str, str]:
        if not HASH_FILE.exists():
            return {}
        try:
            return json.loads(HASH_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_hashes(self, hashes: dict[str, str]) -> None:
        HASH_FILE.write_text(json.dumps(hashes, indent=2), encoding="utf-8")

    def sync_all(self) -> tuple[int, int]:
        """Unduh klip audio yang belum ada atau berubah. Return (downloaded, total)."""
        with self._lock:
            try:
                raw = self._http_get("/audio/manifest", timeout=15)
                manifest = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                logger.warning("Gagal mengambil manifest audio dari server: %s", exc)
                return (0, 0)

            files: dict = manifest.get("files") or {}
            local_hashes = self._load_hashes()
            downloaded = 0

            for filename, meta in files.items():
                dest = CACHE_DIR / Path(filename).name
                remote_hash = meta.get("sha256", "")
                if dest.exists() and local_hashes.get(filename) == remote_hash and dest.stat().st_size > 200:
                    continue

                try:
                    data = self._http_get(meta["url"], timeout=20)
                    tmp = dest.with_suffix(dest.suffix + ".tmp")
                    tmp.write_bytes(data)
                    tmp.replace(dest)
                    local_hashes[filename] = remote_hash
                    downloaded += 1
                except Exception as exc:
                    logger.warning("Gagal unduh klip %s: %s", filename, exc)

            self._save_hashes(local_hashes)
            if downloaded > 0:
                logger.info("Sinkronisasi audio selesai: %d klip baru diunduh (total %d).", downloaded, len(files))
            return (downloaded, len(files))

    def resolve_or_fetch(self, clips: list[str]) -> list[Path]:
        paths: list[Path] = []
        for clip in clips:
            safe = Path(clip).name
            dest = CACHE_DIR / safe
            if not dest.exists():
                url_path = "/audio/chime.wav" if safe == "chime.wav" else f"/audio/clips/{safe}"
                try:
                    data = self._http_get(url_path, timeout=10)
                    dest.write_bytes(data)
                except Exception as exc:
                    logger.warning("Gagal unduh on-demand %s: %s", safe, exc)
                    continue
            if dest.exists():
                paths.append(dest)
        return paths


def create_tray_icon_image(state: str) -> Image.Image:
    """Gambar ikon tray dinamis (hijau=terhubung, kuning=reconnect, abu=mute)."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Lingkaran latar biru DANA
    bg_color = (16, 142, 233, 255) if state != "muted" else (100, 116, 139, 255)
    draw.ellipse((4, 4, 60, 60), fill=bg_color)

    # Bentuk speaker putih sederhana
    draw.polygon([(17, 25), (27, 25), (38, 16), (38, 48), (27, 39), (17, 39)], fill=(255, 255, 255, 255))
    # Gelombang suara
    if state != "muted":
        draw.arc((36, 20, 50, 44), start=300, end=60, fill=(255, 255, 255, 255), width=3)
    else:
        draw.line((41, 24, 51, 40), fill=(254, 202, 202, 255), width=3)
        draw.line((51, 24, 41, 40), fill=(254, 202, 202, 255), width=3)

    # Titik status kanan bawah
    dot_colors = {
        "connected": (34, 197, 94, 255),     # Hijau
        "connecting": (245, 158, 11, 255),   # Kuning/Amber
        "muted": (148, 163, 184, 255),       # Abu
    }
    dot = dot_colors.get(state, (239, 68, 68, 255))
    draw.ellipse((43, 43, 61, 61), fill=(15, 23, 42, 255))
    draw.ellipse((46, 46, 58, 58), fill=dot)
    return img


class QrisTrayApp:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.muted: bool = bool(cfg.get("start_muted", False))
        self.connected: bool = False
        self.stop_event = threading.Event()
        self.audio_queue: queue.Queue[dict] = queue.Queue()
        self.last_event: dict | None = None

        self.player = WindowsAudioPlayer(volume_percent=cfg.get("volume", 100))
        self.cache = AudioCacheManager(cfg)
        self.icon: pystray.Icon | None = None

    def _current_state(self) -> str:
        if self.muted:
            return "muted"
        return "connected" if self.connected else "connecting"

    def _refresh_tray_visual(self) -> None:
        if not self.icon:
            return
        state = self._current_state()
        self.icon.icon = create_tray_icon_image(state)
        status_label = "Terhubung" if self.connected else "Menghubungkan ulang..."
        if self.muted:
            status_label += " (Mute)"
        self.icon.title = f"QRIS Speaker • {status_label}"
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def _show_toast(self, title: str, message: str) -> None:
        if not self.cfg.get("show_toast", True) or not self.icon:
            return
        try:
            self.icon.notify(message, title)
        except Exception as exc:
            logger.debug("Toast notification gagal: %s", exc)

    def _audio_worker(self) -> None:
        """Thread antrean khusus agar dua QRIS masuk bersamaan tidak saling tumpang tindih."""
        while not self.stop_event.is_set():
            try:
                event = self.audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                amount_fmt = event.get("amount_formatted", "Rp 0")
                sender = event.get("sender")
                clips = event.get("clips") or []

                toast_msg = f"{amount_fmt}"
                if sender:
                    toast_msg += f" dari {sender}"
                self._show_toast("QRIS DANA Masuk!", toast_msg)

                if self.muted:
                    logger.info("Mode Mute aktif -> suara dilewati (%s)", amount_fmt)
                    continue

                paths = self.cache.resolve_or_fetch(clips)
                if paths:
                    self.player.play_sequence(paths)
                else:
                    # Fallback beep Windows jika cache kosong dan gagal unduh
                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception as exc:
                logger.error("Error saat memutar audio: %s", exc)
            finally:
                self.audio_queue.task_done()

    def _build_ws_url(self) -> str:
        base = self.cfg["server_url"]
        if base.startswith("https://"):
            ws_base = "wss://" + base[len("https://"):]
        elif base.startswith("http://"):
            ws_base = "ws://" + base[len("http://"):]
        else:
            ws_base = "ws://" + base

        params = urllib.parse.urlencode(
            {
                "key": self.cfg["api_key"],
                "type": "tray",
                "name": self.cfg.get("client_name", "Laptop-Kasir"),
            }
        )
        return f"{ws_base}/ws?{params}"

    async def _ws_loop(self) -> None:
        backoff = 2.0
        ssl_ctx = _ssl_context(self.cfg.get("verify_ssl", True))

        while not self.stop_event.is_set():
            ws_url = self._build_ws_url()
            try:
                logger.info("Menghubungkan ke server: %s", self.cfg["server_url"])
                connect_kwargs = {
                    "ping_interval": 25,
                    "ping_timeout": 15,
                    "close_timeout": 5,
                }
                if ws_url.startswith("wss://") and ssl_ctx is not None:
                    connect_kwargs["ssl"] = ssl_ctx

                async with websockets.connect(ws_url, **connect_kwargs) as ws:
                    self.connected = True
                    backoff = 2.0
                    self._refresh_tray_visual()
                    logger.info("Terhubung ke Homeserver QRIS Speaker!")

                    # Sinkronkan cache audio di background thread begitu terhubung
                    threading.Thread(target=self.cache.sync_all, daemon=True).start()

                    async def keepalive():
                        while not self.stop_event.is_set():
                            await asyncio.sleep(25)
                            try:
                                await ws.send("ping")
                            except Exception:
                                break

                    ka_task = asyncio.create_task(keepalive())
                    try:
                        while not self.stop_event.is_set():
                            try:
                                raw_msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                            except asyncio.TimeoutError:
                                continue

                            if raw_msg == "pong":
                                continue

                            try:
                                data = json.loads(raw_msg)
                            except Exception:
                                continue

                            if data.get("event") == "qris_payment":
                                self.last_event = data
                                logger.info(
                                    "QRIS MASUK: %s (sender=%s)",
                                    data.get("amount_formatted"),
                                    data.get("sender") or "-",
                                )
                                self.audio_queue.put(data)
                    finally:
                        ka_task.cancel()

            except websockets.exceptions.InvalidStatus as exc:
                logger.error("Koneksi ditolak server (%s). Cek API_KEY di config.json!", exc)
            except Exception as exc:
                logger.warning("Koneksi WebSocket terputus: %s", exc)

            self.connected = False
            self._refresh_tray_visual()
            if self.stop_event.is_set():
                break

            logger.info("Menghubungkan ulang dalam %.0f detik...", backoff)
            for _ in range(int(backoff * 2)):
                if self.stop_event.is_set():
                    break
                await asyncio.sleep(0.5)
            backoff = min(backoff * 1.5, 30.0)

    def _ws_thread_entry(self) -> None:
        asyncio.run(self._ws_loop())

    # --- Menu Callbacks ---
    def _status_text(self, _item) -> str:
        name = self.cfg.get("client_name", "Laptop-Kasir")
        if self.connected:
            return f"Status: Terhubung ({name})"
        return f"Status: Menghubungkan ulang... ({name})"

    def _on_test_local(self, _icon, _item) -> None:
        sample = {
            "event": "qris_payment",
            "amount": 25000,
            "amount_formatted": "Rp 25.000",
            "sender": "Tes Lokal",
            "clips": ["chime.wav", "intro.mp3", "dua.mp3", "puluh.mp3", "lima.mp3", "ribu.mp3", "rupiah.mp3"],
        }
        self.audio_queue.put(sample)

    def _on_replay_last(self, _icon, _item) -> None:
        if self.last_event:
            self.audio_queue.put(self.last_event)
        else:
            self._show_toast("QRIS Speaker", "Belum ada transaksi terakhir untuk diputar ulang.")

    def _on_open_dashboard(self, _icon, _item) -> None:
        webbrowser.open(self.cfg["server_url"])

    def _on_toggle_mute(self, _icon, _item) -> None:
        self.muted = not self.muted
        self._refresh_tray_visual()
        logger.info("Mute diubah ke: %s", self.muted)

    def _on_sync_audio(self, _icon, _item) -> None:
        def _run():
            dl, total = self.cache.sync_all()
            self._show_toast("Sinkronisasi Audio", f"{dl} klip baru diunduh (total {total} klip siap).")

        threading.Thread(target=_run, daemon=True).start()

    def _on_quit(self, icon, _item) -> None:
        logger.info("Menutup QRIS Speaker Tray Agent...")
        self.stop_event.set()
        icon.stop()

    def run(self) -> None:
        threading.Thread(target=self._audio_worker, daemon=True).start()
        threading.Thread(target=self._ws_thread_entry, daemon=True).start()

        menu = pystray.Menu(
            pystray.MenuItem(self._status_text, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Test Suara Lokal (Rp 25.000)", self._on_test_local),
            pystray.MenuItem("Putar Ulang Terakhir", self._on_replay_last),
            pystray.MenuItem("Buka Dashboard Web", self._on_open_dashboard),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Mute Suara",
                self._on_toggle_mute,
                checked=lambda _item: self.muted,
            ),
            pystray.MenuItem("Sinkron Ulang Audio", self._on_sync_audio),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Keluar", self._on_quit),
        )

        self.icon = pystray.Icon(
            "qris_speaker",
            create_tray_icon_image(self._current_state()),
            "QRIS Speaker • Menghubungkan...",
            menu,
        )
        self.icon.run()


def main() -> None:
    cfg = load_config()
    logger.info("Memulai QRIS Speaker Tray Agent | Server: %s", cfg["server_url"])
    app = QrisTrayApp(cfg)
    app.run()


if __name__ == "__main__":
    main()
