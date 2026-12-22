from datetime import timedelta, timezone
import os
from pathlib import Path
from zoneinfo import ZoneInfo


def _env_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None or not val.strip():
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


def _load_timezone(name: str):
    try:
        return ZoneInfo(name)
    except Exception:
        fallback_offsets = {
            "asia/jakarta": 7,
            "asia/pontianak": 7,
            "asia/makassar": 8,
            "asia/jayapura": 9,
        }
        hours = fallback_offsets.get(name.lower())
        if hours is not None:
            return timezone(timedelta(hours=hours))
        return timezone.utc


BASE_DIR = Path(__file__).resolve().parent.parent

API_KEY: str = os.getenv("API_KEY", "ganti-api-key-rahasia-ini").strip()
PORT: int = _env_int("PORT", 8765)
TIMEZONE_NAME: str = os.getenv("TIMEZONE", "Asia/Jakarta").strip()
TIMEZONE = _load_timezone(TIMEZONE_NAME)

TTS_VOICE: str = os.getenv("TTS_VOICE", "id-ID-GadisNeural").strip()
TTS_RATE: str = os.getenv("TTS_RATE", "+5%").strip()
DEDUP_WINDOW_SECONDS: int = _env_int("DEDUP_WINDOW_SECONDS", 15)
STRICT_DANA_PACKAGE: bool = _env_bool("STRICT_DANA_PACKAGE", False)

DANA_PACKAGES: set[str] = {
    p.strip().lower()
    for p in os.getenv("DANA_PACKAGES", "id.dana,id.dana.business").split(",")
    if p.strip()
}

DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
AUDIO_DIR = Path(os.getenv("AUDIO_DIR", str(BASE_DIR / "audio")))
WEB_DIR = BASE_DIR / "web"

DATA_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
(AUDIO_DIR / "clips").mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "qris.db"
