import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from .config import settings

def now_iso():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def db():
    conn = sqlite3.connect(settings.database_path, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.executescript(
            "CREATE TABLE IF NOT EXISTS customers("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,"
            "phone TEXT NOT NULL UNIQUE,preferred_language TEXT DEFAULT 'en-IN',"
            "consent_outbound INTEGER DEFAULT 0,card_expiry TEXT,"
            "kyc_status TEXT DEFAULT 'pending',created_at TEXT NOT NULL);"
            "CREATE TABLE IF NOT EXISTS calls("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,call_id TEXT NOT NULL UNIQUE,"
            "customer_id INTEGER,phone TEXT NOT NULL,direction TEXT NOT NULL,"
            "purpose TEXT,status TEXT NOT NULL,outcome TEXT,transcript TEXT DEFAULT '',"
            "started_at TEXT NOT NULL,ended_at TEXT,last_error TEXT);"
            "CREATE TABLE IF NOT EXISTS messages("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,call_id TEXT,role TEXT,"
            "content TEXT,created_at TEXT);"
            "CREATE INDEX IF NOT EXISTS idx_calls_phone ON calls(phone);"
        )


def create_call(call_id, phone="unavailable", direction="inbound"):
    """Create a new call record."""
    with db() as c:
        c.execute(
            """
            INSERT INTO calls (
                call_id, phone, direction, status, started_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (call_id, phone, direction, "started", now_iso())
        )


def save_message(call_id, role, content):
    """Save one conversation message."""
    with db() as c:
        c.execute(
            """
            INSERT INTO messages (
                call_id, role, content, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (call_id, role, content, now_iso())
        )

        c.execute(
            """
            UPDATE calls
            SET transcript = COALESCE(transcript, '') || ?
            WHERE call_id = ?
            """,
            (f"\n{role}: {content}", call_id)
        )


def end_call(call_id, status="completed"):
    """Record the end of a call."""
    with db() as c:
        c.execute(
            """
            UPDATE calls
            SET status = ?, ended_at = ?
            WHERE call_id = ?
            """,
            (status, now_iso(), call_id)
        )

