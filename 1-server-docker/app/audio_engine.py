import asyncio
import hashlib
import json
import logging
import math
from pathlib import Path
import struct
from typing import Any
import wave

from app.config import AUDIO_DIR, TTS_RATE, TTS_VOICE

logger = logging.getLogger("qris.audio")

CLIPS_DIR = AUDIO_DIR / "clips"
CHIME_PATH = AUDIO_DIR / "chime.wav"
META_PATH = CLIPS_DIR / ".meta.json"

# Kosakata suara offline ala soundbox QRIS asli (~22 file kecil)
VOCABULARY: dict[str, str] = {
    "intro": "Pembayaran QRIS masuk",
    "rupiah": "rupiah",
    "nol": "nol",
    "satu": "satu",
    "dua": "dua",
    "tiga": "tiga",
    "empat": "empat",
    "lima": "lima",
    "enam": "enam",
    "tujuh": "tujuh",
    "delapan": "delapan",
    "sembilan": "sembilan",
    "sepuluh": "sepuluh",
    "sebelas": "sebelas",
    "belas": "belas",
    "puluh": "puluh",
    "seratus": "seratus",
    "ratus": "ratus",
    "seribu": "seribu",
    "ribu": "ribu",
    "juta": "juta",
}

_gen_lock = asyncio.Lock()
_ready_status: dict[str, Any] = {
    "ready": False,
    "generating": False,
    "voice": TTS_VOICE,
    "rate": TTS_RATE,
    "clips_count": 0,
    "total_clips": len(VOCABULARY),
    "last_error": None,
}


def generate_chime_wav(path: Path = CHIME_PATH) -> Path:
    """Buat file chime.wav (bunyi ding-dong kasir jernih) tanpa library eksternal."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 1000:
        return path

    sample_rate = 44100
    notes = [
        (1046.50, 0.00, 0.24, 0.45),  # C6
        (1318.51, 0.14, 0.42, 0.48),  # E6
    ]
    total_duration = 0.60
    num_samples = int(sample_rate * total_duration)

    samples = bytearray()
    for i in range(num_samples):
        t = i / sample_rate
        val = 0.0
        for freq, start, dur, amp in notes:
            if start <= t < start + dur:
                lt = t - start
                # Envelope cepat naik, meluruh halus seperti bel
                attack = min(1.0, lt / 0.012)
                decay = math.exp(-lt * 6.5)
                env = attack * decay
                # Nada dasar + sedikit harmonik oktaf agar renyah di speaker laptop
                tone = (
                    0.82 * math.sin(2.0 * math.pi * freq * lt)
                    + 0.14 * math.sin(2.0 * math.pi * freq * 2.0 * lt)
                    + 0.04 * math.sin(2.0 * math.pi * freq * 3.0 * lt)
                )
                val += amp * env * tone

        val = max(-0.95, min(0.95, val))
        samples.extend(struct.pack("<h", int(val * 32767)))

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(samples))

    logger.info("Generated chime.wav at %s", path)
    return path


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _load_meta() -> dict[str, Any]:
    if not META_PATH.exists():
        return {}
    try:
        return json.loads(META_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_meta(meta: dict[str, Any]) -> None:
    META_PATH.parent.mkdir(parents=True, exist_ok=True)
    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")


async def _generate_single_clip(key: str, text: str, dest: Path) -> None:
    import edge_tts

    tmp_path = dest.with_suffix(".mp3.tmp")
    communicate = edge_tts.Communicate(text=text, voice=TTS_VOICE, rate=TTS_RATE)
    await communicate.save(str(tmp_path))
    tmp_path.replace(dest)


async def ensure_audio_clips(force: bool = False) -> dict[str, Any]:
    """Pastikan chime.wav dan seluruh klip suara offline sudah tersedia."""
    async with _gen_lock:
        generate_chime_wav()
        CLIPS_DIR.mkdir(parents=True, exist_ok=True)

        meta = _load_meta()
        voice_changed = (
            meta.get("voice") != TTS_VOICE or meta.get("rate") != TTS_RATE
        )
        need_force = force or voice_changed

        _ready_status["generating"] = True
        _ready_status["last_error"] = None
        _ready_status["voice"] = TTS_VOICE
        _ready_status["rate"] = TTS_RATE

        generated = 0
        for key, text in VOCABULARY.items():
            dest = CLIPS_DIR / f"{key}.mp3"
            if dest.exists() and dest.stat().st_size > 200 and not need_force:
                generated += 1
                continue

            try:
                logger.info("Generating audio clip '%s' (%s)...", key, text)
                await _generate_single_clip(key, text, dest)
                generated += 1
            except Exception as exc:
                logger.warning("Failed generating clip '%s': %s", key, exc)
                _ready_status["last_error"] = str(exc)

        _ready_status["clips_count"] = generated
        _ready_status["ready"] = generated == len(VOCABULARY)
        _ready_status["generating"] = False

        if _ready_status["ready"]:
            _save_meta({"voice": TTS_VOICE, "rate": TTS_RATE})
            logger.info(
                "All %d offline soundbox clips ready (%s).", generated, TTS_VOICE
            )

        return dict(_ready_status)


def get_audio_status() -> dict[str, Any]:
    existing = sum(
        1
        for key in VOCABULARY
        if (CLIPS_DIR / f"{key}.mp3").exists()
        and (CLIPS_DIR / f"{key}.mp3").stat().st_size > 200
    )
    status = dict(_ready_status)
    status["clips_count"] = existing
    status["ready"] = existing == len(VOCABULARY)
    return status


def get_audio_manifest() -> dict[str, Any]:
    """Manifest file audio + hash untuk sinkronisasi cache 1x di Laptop Kasir."""
    generate_chime_wav()
    files: dict[str, dict[str, Any]] = {}

    if CHIME_PATH.exists():
        files["chime.wav"] = {
            "url": "/audio/chime.wav",
            "sha256": _file_sha256(CHIME_PATH),
            "size": CHIME_PATH.stat().st_size,
        }

    for key in VOCABULARY:
        p = CLIPS_DIR / f"{key}.mp3"
        if p.exists() and p.stat().st_size > 200:
            filename = f"{key}.mp3"
            files[filename] = {
                "url": f"/audio/clips/{filename}",
                "sha256": _file_sha256(p),
                "size": p.stat().st_size,
            }

    return {
        "voice": TTS_VOICE,
        "rate": TTS_RATE,
        "ready": len(files) == len(VOCABULARY) + 1,
        "count": len(files),
        "files": files,
    }


def resolve_clip_path(filename: str) -> Path | None:
    safe_name = Path(filename).name
    if safe_name == "chime.wav":
        generate_chime_wav()
        return CHIME_PATH
    if not safe_name.endswith(".mp3"):
        return None
    key = safe_name[:-4]
    if key not in VOCABULARY:
        return None
    path = CLIPS_DIR / safe_name
    if not path.exists():
        return None
    return path
