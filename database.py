import os
import sqlite3
from pathlib import Path

# Database location can be overridden in production, e.g.
# DATABASE_PATH=/var/data/attendance.db on a persistent Render disk.
BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = Path(
    os.getenv(
        "DATABASE_PATH",
        str(BASE_DIR / "database" / "attendance.db")
    )
).expanduser()
DATABASE_DIR = DATABASE_PATH.parent


def get_db_connection():
    """Open a resilient SQLite connection suitable for a small production app."""
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(
        DATABASE_PATH,
        timeout=15,
        isolation_level=None,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_db():
    conn = get_db_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_name TEXT NOT NULL,
                event_type TEXT NOT NULL DEFAULT 'Other',
                event_date TEXT NOT NULL,
                venue TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'completed'))
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                register_number TEXT NOT NULL UNIQUE,
                student_name TEXT NOT NULL,
                branch TEXT NOT NULL,
                year INTEGER NOT NULL
                    CHECK (year BETWEEN 1 AND 4)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                event_id INTEGER NOT NULL,
                check_in_time TEXT NOT NULL DEFAULT (
                    datetime('now', 'localtime')
                ),

                FOREIGN KEY (student_id)
                    REFERENCES students(id),

                FOREIGN KEY (event_id)
                    REFERENCES events(id),

                UNIQUE (student_id, event_id)
            )
        """)

        columns = [
            row[1]
            for row in conn.execute("PRAGMA table_info(events)").fetchall()
        ]
        if "event_type" not in columns:
            conn.execute(
                "ALTER TABLE events ADD COLUMN event_type TEXT NOT NULL DEFAULT 'Other'"
            )
    finally:
        conn.close()


def get_all_events():
    conn = get_db_connection()
    try:
        return conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
    finally:
        conn.close()


def get_event(event_id):
    conn = get_db_connection()
    try:
        return conn.execute(
            "SELECT * FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
    print(f"Database location: {DATABASE_PATH}")
