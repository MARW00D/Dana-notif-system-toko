import asyncio
from contextlib import asynccontextmanager
import csv
import io
import logging
import secrets
from typing import Any, Optional

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.audio_engine import (
    ensure_audio_clips,
    generate_chime_wav,
    get_audio_manifest,
    get_audio_status,
    resolve_clip_path,
)
from app.config import (
    API_KEY,
    DANA_PACKAGES,
    DEDUP_WINDOW_SECONDS,
    STRICT_DANA_PACKAGE,
    WEB_DIR,
)
from app.database import (
    clear_raw_notifications,
    clear_transactions,
    delete_transaction,
    get_summary,
    get_transaction_by_id,
    init_db,
    is_duplicate_transaction,
    list_raw_notifications,
    list_transactions,
    log_raw_notification,
    save_transaction,
)
from app.parser import (
    build_speech_clips,
    format_rupiah,
    parse_dana_notification,
    terbilang_sentence,
)
from app.ws_manager import ws_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("qris.server")


def _verify_key(provided: Optional[str]) -> bool:
    if not provided:
        return False
    return secrets.compare_digest(provided.strip(), API_KEY)


async def require_api_key(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    key: Optional[str] = Query(default=None),
) -> str:
    token = x_api_key or key
    if not _verify_key(token):
        raise HTTPException(status_code=401, detail="API Key tidak valid atau kosong")
    return token or ""


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    generate_chime_wav()
    if API_KEY == "ganti-api-key-rahasia-ini":
        logger.warning(
            "PERINGATAN: Anda masih memakai API_KEY default! Segera ubah di file .env"
        )
    # Generate klip audio offline di background agar server langsung siap melayani
    asyncio.create_task(ensure_audio_clips(force=False))
    yield


app = FastAPI(
    title="QRIS Speaker Server",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TestPaymentRequest(BaseModel):
    amount: int = Field(ge=1, le=999_999_999, default=25000)
    sender: Optional[str] = Field(default="Simulasi Pelanggan", max_length=60)


def _build_qris_event(tx: dict[str, Any], replay: bool = False) -> dict[str, Any]:
    amount = int(tx["amount"])
    return {
        "event": "qris_payment",
        "replay": replay,
        "transaction": tx,
        "amount": amount,
        "amount_formatted": format_rupiah(amount),
        "sender": tx.get("sender"),
        "speech_text": terbilang_sentence(amount),
        "clips": build_speech_clips(amount),
        "summary": get_summary(),
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "audio": get_audio_status(),
        "clients_connected": len(ws_manager.get_clients_snapshot()),
    }


@app.post("/notify")
async def receive_notification(
    request: Request,
    _key: str = Depends(require_api_key),
):
    """
    Endpoint utama yang dipanggil oleh MacroDroid di Realme 5.
    Mendukung JSON body maupun form-urlencoded.
    """
    title = ""
    text = ""
    app_package = ""

    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Format JSON tidak valid")
        if isinstance(body, dict):
            title = str(body.get("title") or body.get("not_title") or "").strip()
            text = str(
                body.get("text")
                or body.get("body")
                or body.get("message")
                or body.get("not_text")
                or ""
            ).strip()
            app_package = str(
                body.get("app") or body.get("package") or body.get("not_app_package") or ""
            ).strip()
    else:
        form = await request.form()
        title = str(form.get("title") or "").strip()
        text = str(form.get("text") or form.get("message") or "").strip()
        app_package = str(form.get("app") or form.get("package") or "").strip()

    parsed = parse_dana_notification(
        title=title,
        text=text,
        app_package=app_package,
        allowed_packages=DANA_PACKAGES,
        strict_package=STRICT_DANA_PACKAGE,
    )

    if not parsed.matched or parsed.amount is None:
        log_raw_notification(
            title=title,
            text=text,
            app_package=app_package,
            matched=False,
            reason=parsed.reason,
            parsed_amount=parsed.amount,
        )
        logger.info(
            "Notifikasi diabaikan (%s) | app=%s | title=%r | text=%r",
            parsed.reason,
            app_package,
            title,
            text,
        )
        return JSONResponse(
            status_code=200,
            content={
                "status": "ignored",
                "reason": parsed.reason,
            },
        )

    combined_raw = f"{title} | {text}".strip(" |")
    if is_duplicate_transaction(parsed.amount, combined_raw, DEDUP_WINDOW_SECONDS):
        log_raw_notification(
            title=title,
            text=text,
            app_package=app_package,
            matched=False,
            reason="duplicate_suppressed",
            parsed_amount=parsed.amount,
        )
        logger.info("Duplikat diabaikan: %s", format_rupiah(parsed.amount))
        return JSONResponse(
            status_code=200,
            content={"status": "duplicate_ignored", "amount": parsed.amount},
        )

    log_raw_notification(
        title=title,
        text=text,
        app_package=app_package,
        matched=True,
        reason="ok",
        parsed_amount=parsed.amount,
    )

    tx = save_transaction(
        amount=parsed.amount,
        sender=parsed.sender,
        title=title,
        raw_text=combined_raw,
        app_package=app_package or "id.dana",
        source="macrodroid",
    )

    event = _build_qris_event(tx, replay=False)
    delivered = await ws_manager.broadcast(event)
    logger.info(
        "QRIS MASUK %s (sender=%s) -> dikirim ke %d speaker/client",
        format_rupiah(parsed.amount),
        parsed.sender or "-",
        delivered,
    )

    return {
        "status": "ok",
        "transaction": tx,
        "delivered_clients": delivered,
    }


@app.post("/api/test")
async def test_payment(
    payload: TestPaymentRequest,
    _key: str = Depends(require_api_key),
):
    """Simulasi transaksi QRIS masuk untuk mengetes speaker Laptop Kasir."""
    tx = save_transaction(
        amount=payload.amount,
        sender=payload.sender,
        title="Simulasi QRIS DANA",
        raw_text=f"Simulasi pembayaran QRIS sebesar {format_rupiah(payload.amount)}",
        app_package="test.simulator",
        source="test",
    )
    event = _build_qris_event(tx, replay=False)
    delivered = await ws_manager.broadcast(event)
    return {
        "status": "ok",
        "transaction": tx,
        "delivered_clients": delivered,
        "event": event,
    }


@app.post("/api/replay/{tx_id}")
async def replay_transaction(
    tx_id: int,
    _key: str = Depends(require_api_key),
):
    tx = get_transaction_by_id(tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")
    event = _build_qris_event(tx, replay=True)
    delivered = await ws_manager.broadcast(event)
    return {"status": "ok", "delivered_clients": delivered, "event": event}


@app.get("/api/transactions")
async def api_transactions(
    limit: int = Query(default=50, ge=1, le=500),
    date: Optional[str] = Query(default=None),
    _key: str = Depends(require_api_key),
):
    return {
        "summary": get_summary(date),
        "transactions": list_transactions(limit=limit, date_filter=date),
        "clients": ws_manager.get_clients_snapshot(),
        "audio": get_audio_status(),
    }


@app.get("/api/raw-logs")
async def api_raw_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _key: str = Depends(require_api_key),
):
    return {"logs": list_raw_notifications(limit=limit)}


@app.delete("/api/transactions/{tx_id}")
async def api_delete_transaction(
    tx_id: int,
    _key: str = Depends(require_api_key),
):
    deleted = delete_transaction(tx_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")
    return {"status": "ok", "deleted_id": tx_id, "summary": get_summary()}


@app.delete("/api/transactions")
async def api_clear_transactions(
    only_test: bool = Query(default=False),
    _key: str = Depends(require_api_key),
):
    count = clear_transactions(only_test=only_test)
    return {"status": "ok", "deleted_count": count, "summary": get_summary()}


@app.delete("/api/raw-logs")
async def api_clear_raw_logs(
    _key: str = Depends(require_api_key),
):
    count = clear_raw_notifications()
    return {"status": "ok", "deleted_count": count}


@app.get("/api/export.csv")
async def api_export_csv(
    date: Optional[str] = Query(default=None),
    _key: str = Depends(require_api_key),
):
    rows = list_transactions(limit=5000, date_filter=date)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["ID", "Waktu", "Tanggal", "Nominal (Rp)", "Pengirim", "Sumber", "Teks Asli"]
    )
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["created_at"],
                r["created_date"],
                r["amount"],
                r.get("sender") or "",
                r.get("source") or "",
                r.get("raw_text") or "",
            ]
        )
    buf.seek(0)
    filename = f"qris_riwayat_{date or 'semua'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/audio/manifest")
async def audio_manifest(_key: str = Depends(require_api_key)):
    return get_audio_manifest()


@app.post("/api/audio/regenerate")
async def audio_regenerate(_key: str = Depends(require_api_key)):
    status = await ensure_audio_clips(force=True)
    return status


@app.get("/audio/chime.wav")
async def serve_chime():
    path = resolve_clip_path("chime.wav")
    if not path:
        raise HTTPException(status_code=404, detail="chime.wav belum tersedia")
    return FileResponse(path, media_type="audio/wav")


@app.get("/audio/clips/{filename}")
async def serve_clip(filename: str):
    path = resolve_clip_path(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Klip audio tidak ditemukan")
    return FileResponse(path, media_type="audio/mpeg")


@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    key: Optional[str] = Query(default=None),
    client_type: str = Query(default="web", alias="type"),
    client_name: str = Query(default="Browser", alias="name"),
):
    header_key = websocket.headers.get("x-api-key")
    if not _verify_key(key or header_key):
        await websocket.close(code=4401, reason="Unauthorized")
        return

    await ws_manager.connect(
        websocket,
        client_type=client_type[:20],
        client_name=client_name[:40],
    )
    try:
        # Kirim snapshot awal begitu tersambung
        await websocket.send_json(
            {
                "event": "welcome",
                "summary": get_summary(),
                "clients": ws_manager.get_clients_snapshot(),
                "audio": get_audio_status(),
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket closed (%s): %s", client_name, exc)
    finally:
        await ws_manager.disconnect(websocket)


# Sajikan Web Dashboard statis
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
async def index_page():
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        return {"message": "QRIS Speaker Server berjalan. Folder web/ belum tersedia."}
    return FileResponse(index_file)
