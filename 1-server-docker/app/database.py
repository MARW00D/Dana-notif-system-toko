from datetime import datetime
import sqlite3
from typing import Any, Optional

from app.config import DB_PATH, TIMEZONE


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _connect()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount INTEGER NOT NULL,
                sender TEXT,
                title TEXT,
                raw_text TEXT,
                app_package TEXT,
                source TEXT NOT NULL DEFAULT 'macrodroid',
                created_at TEXT NOT NULL,
                created_date TEXT NOT NULL,
                created_ts REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_date
                ON transactions(created_date);

            CREATE INDEX IF NOT EXISTS idx_transactions_ts
                ON transactions(created_ts);

            CREATE TABLE IF NOT EXISTS raw_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                text TEXT,
                app_package TEXT,
                matched INTEGER NOT NULL DEFAULT 0,
                reason TEXT,
                parsed_amount INTEGER,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def now_local() -> datetime:
    return datetime.now(TIMEZONE)


def log_raw_notification(
    title: str,
    text: str,
    app_package: str,
    matched: bool,
    reason: str,
    parsed_amount: Optional[int],
) -> int:
    dt = now_local()
    conn = _connect()
    try:
        cur = conn.execute(
            """
            INSERT INTO raw_notifications
                (title, text, app_package, matched, reason, parsed_amount, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                text,
                app_package,
                1 if matched else 0,
                reason,
                parsed_amount,
                dt.isoformat(timespec="seconds"),
            ),
        )
        # Jaga agar tabel raw_notifications tidak membengkak (simpan 300 terbaru)
        conn.execute(
            """
            DELETE FROM raw_notifications
            WHERE id NOT IN (
                SELECT id FROM raw_notifications ORDER BY id DESC LIMIT 300
            )
            """
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def is_duplicate_transaction(
    amount: int, raw_text: str, window_seconds: int
) -> bool:
    if window_seconds <= 0:
        return False
    cutoff = now_local().timestamp() - window_seconds
    conn = _connect()
    try:
        row = conn.execute(
            """
            SELECT id FROM transactions
            WHERE amount = ? AND raw_text = ? AND created_ts >= ?
            ORDER BY id DESC LIMIT 1
            """,
            (amount, raw_text, cutoff),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def save_transaction(
    amount: int,
    sender: Optional[str],
    title: str,
    raw_text: str,
    app_package: str,
    source: str = "macrodroid",
) -> dict[str, Any]:
    dt = now_local()
    created_at = dt.isoformat(timespec="seconds")
    created_date = dt.strftime("%Y-%m-%d")
    created_ts = dt.timestamp()

    conn = _connect()
    try:
        cur = conn.execute(
            """
            INSERT INTO transactions
                (amount, sender, title, raw_text, app_package, source, created_at, created_date, created_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                amount,
                sender,
                title,
                raw_text,
                app_package,
                source,
                created_at,
                created_date,
                created_ts,
            ),
        )
        conn.commit()
        tx_id = int(cur.lastrowid)
        return {
            "id": tx_id,
            "amount": amount,
            "sender": sender,
            "title": title,
            "raw_text": raw_text,
            "app_package": app_package,
            "source": source,
            "created_at": created_at,
            "created_date": created_date,
        }
    finally:
        conn.close()


def get_transaction_by_id(tx_id: int) -> Optional[dict[str, Any]]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (tx_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_transactions(
    limit: int = 50, date_filter: Optional[str] = None
) -> list[dict[str, Any]]:
    conn = _connect()
    try:
        if date_filter:
            rows = conn.execute(
                """
                SELECT * FROM transactions
                WHERE created_date = ?
                ORDER BY id DESC LIMIT ?
                """,
                (date_filter, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM transactions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_summary(date_str: Optional[str] = None) -> dict[str, Any]:
    target_date = date_str or now_local().strftime("%Y-%m-%d")
    conn = _connect()
    try:
        row = conn.execute(
            """
            SELECT
                COALESCE(SUM(amount), 0) AS total_amount,
                COUNT(*) AS total_count
            FROM transactions
            WHERE created_date = ? AND source != 'test'
            """,
            (target_date,),
        ).fetchone()
        all_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(amount), 0) AS total_amount_with_test,
                COUNT(*) AS total_count_with_test
            FROM transactions
            WHERE created_date = ?
            """,
            (target_date,),
        ).fetchone()
        return {
            "date": target_date,
            "total_today": int(row["total_amount"]),
            "count_today": int(row["total_count"]),
            "total_today_all": int(all_row["total_amount_with_test"]),
            "count_today_all": int(all_row["total_count_with_test"]),
        }
    finally:
        conn.close()


def list_raw_notifications(limit: int = 50) -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM raw_notifications ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_transaction(tx_id: int) -> bool:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def clear_transactions(only_test: bool = False) -> int:
    conn = _connect()
    try:
        if only_test:
            cur = conn.execute("DELETE FROM transactions WHERE source = 'test'")
        else:
            cur = conn.execute("DELETE FROM transactions")
        conn.commit()
        return int(cur.rowcount)
    finally:
        conn.close()


def clear_raw_notifications() -> int:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM raw_notifications")
        conn.commit()
        return int(cur.rowcount)
    finally:
        conn.close()
