import os

from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

# Always load the project's local .env file when running locally.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")


class CompatRow(dict):
    """Dictionary row that also supports SQLite-style numeric indexing."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class CompatResult:
    def __init__(self, cursor):
        self.cursor = cursor

    def fetchone(self):
        row = self.cursor.fetchone()
        return CompatRow(row) if row is not None else None

    def fetchall(self):
        return [CompatRow(row) for row in self.cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class EmptyResult:
    def fetchone(self):
        return None

    def fetchall(self):
        return []


# Reuse PostgreSQL connections between requests. This avoids creating a new
# TCP/TLS connection to Neon for every scan.
_connection_pool = None


def _get_pool():
    global _connection_pool

    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is not set. Add your Neon PostgreSQL connection "
            "string to .env for local development or Render Environment Variables."
        )

    if _connection_pool is None:
        _connection_pool = ThreadedConnectionPool(
            minconn=1,
            maxconn=5,
            dsn=DATABASE_URL,
        )

    return _connection_pool


class CompatConnection:
    """Small compatibility wrapper for the application's existing DB calls."""

    def __init__(self, conn, pool):
        self._conn = conn
        self._pool = pool
        self._closed = False

    def execute(self, query, params=()):
        # Existing application SQL uses SQLite's ? placeholders.
        query = query.replace("?", "%s")

        # Ignore any SQLite-only PRAGMA calls left in application code.
        if query.strip().lower().startswith("pragma "):
            return EmptyResult()

        cursor = self._conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(query, params or ())
        return CompatResult(cursor)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        if self._closed:
            return

        self._closed = True

        try:
            # Never return a connection with an open transaction to the pool.
            self._conn.rollback()
        except Exception:
            pass

        self._pool.putconn(self._conn)


def get_db_connection():
    pool = _get_pool()
    conn = pool.getconn()

    try:
        # A pooled connection may have been left in a transaction by a
        # previous request if an exception occurred.
        conn.rollback()
    except Exception:
        pass

    return CompatConnection(conn, pool)


def init_db():
    conn = get_db_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id SERIAL PRIMARY KEY,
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
                id SERIAL PRIMARY KEY,
                register_number TEXT NOT NULL UNIQUE,
                student_name TEXT NOT NULL,
                branch TEXT NOT NULL,
                year INTEGER NOT NULL
                    CHECK (year BETWEEN 1 AND 4)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id SERIAL PRIMARY KEY,
                student_id INTEGER NOT NULL,
                event_id INTEGER NOT NULL,
                check_in_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(id),
                FOREIGN KEY (event_id) REFERENCES events(id),
                UNIQUE (student_id, event_id)
            )
        """)

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_all_events():
    conn = get_db_connection()
    try:
        return conn.execute(
            "SELECT * FROM events ORDER BY id DESC"
        ).fetchall()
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
    print("Neon PostgreSQL database initialized successfully!")
