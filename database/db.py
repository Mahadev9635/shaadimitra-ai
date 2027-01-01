import os, sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.getenv("DATABASE_PATH", "data/shaadimitra.db"))

def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript("""
        PRAGMA journal_mode = WAL;
        PRAGMA foreign_keys = ON;
        CREATE TABLE IF NOT EXISTS weddings (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, bride_name TEXT NOT NULL,
            groom_name TEXT NOT NULL, wedding_date TEXT, city TEXT,
            total_budget REAL NOT NULL DEFAULT 0, gallery_code TEXT NOT NULL,
            gallery_pin_hash TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            email TEXT NOT NULL, name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','photographer','guest')),
            password_hash TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1,
            UNIQUE(wedding_id, email),
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS albums (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            event_name TEXT NOT NULL, title TEXT NOT NULL, is_private INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL, album_id INTEGER NOT NULL,
            event_name TEXT NOT NULL, filename TEXT NOT NULL, storage_key TEXT NOT NULL,
            thumb_key TEXT, mime_type TEXT NOT NULL, size_bytes INTEGER NOT NULL,
            uploaded_by TEXT, uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE,
            FOREIGN KEY(album_id) REFERENCES albums(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS guests (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            full_name TEXT NOT NULL, family_group TEXT, phone TEXT,
            adults INTEGER NOT NULL DEFAULT 1, children INTEGER NOT NULL DEFAULT 0,
            invite_status TEXT NOT NULL DEFAULT 'Sent', rsvp_status TEXT NOT NULL DEFAULT 'Pending',
            checkin_token TEXT UNIQUE NOT NULL, checked_in INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS vendors (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            category TEXT NOT NULL, name TEXT NOT NULL, phone TEXT,
            quote_amount REAL NOT NULL DEFAULT 0, advance_paid REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Booked', notes TEXT,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL, vendor_id INTEGER,
            category TEXT NOT NULL, title TEXT NOT NULL, amount REAL NOT NULL, paid_amount REAL NOT NULL DEFAULT 0,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE,
            FOREIGN KEY(vendor_id) REFERENCES vendors(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            event_name TEXT NOT NULL, event_date TEXT NOT NULL, start_time TEXT,
            venue TEXT, owner_name TEXT, checklist TEXT,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            title TEXT NOT NULL, assigned_to TEXT, due_date TEXT,
            priority TEXT NOT NULL DEFAULT 'Normal', status TEXT NOT NULL DEFAULT 'Pending',
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS consent_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wedding_id TEXT NOT NULL,
            session_token TEXT NOT NULL, consent_given INTEGER NOT NULL,
            deleted INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(wedding_id) REFERENCES weddings(id) ON DELETE CASCADE
        );
        """)

@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
