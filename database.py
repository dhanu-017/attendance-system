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
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL DEFAULT '',
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                role TEXT NOT NULL DEFAULT 'user'
                    CHECK (role IN ('super_admin', 'user')),
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'users_role_check'
                      AND conrelid = 'users'::regclass
                ) THEN
                    ALTER TABLE users DROP CONSTRAINT users_role_check;
                END IF;
            END $$;
        """)
        conn.execute("""
            UPDATE users
            SET role = 'super_admin'
            WHERE role = 'admin'
        """)
        conn.execute("""
            ALTER TABLE users
            ADD CONSTRAINT users_role_check
            CHECK (role IN ('super_admin', 'user'))
        """)

        admin_username = os.getenv("ADMIN_USERNAME")
        if admin_username:
            conn.execute("""
                INSERT INTO users (username, email, password_hash, is_active, role)
                VALUES (?, ?, '', TRUE, 'super_admin')
                ON CONFLICT (username) DO UPDATE SET
                    role = 'super_admin',
                    is_active = TRUE
            """, (admin_username.strip(), f"{admin_username.strip().lower()}@local.invalid"))

        super_admin = conn.execute("""
            SELECT id FROM users
            WHERE role = 'super_admin'
            ORDER BY id ASC
            LIMIT 1
        """).fetchone()

        if super_admin is None:
            raise RuntimeError("Could not create the legacy Super Admin account.")
        super_admin_id = super_admin["id"]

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

        # Add ownership columns to existing installations without rebuilding
        # or deleting historical rows.
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT")
        conn.execute("""
            UPDATE users
            SET email = LOWER(username) || '@local.invalid'
            WHERE email IS NULL OR email = ''
        """)
        conn.execute("ALTER TABLE users ALTER COLUMN email SET NOT NULL")
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE")
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user'")
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP")
        conn.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS owner_id INTEGER")
        conn.execute("ALTER TABLE students ADD COLUMN IF NOT EXISTS owner_id INTEGER")

        conn.execute("""
            UPDATE events
            SET owner_id = ?
            WHERE owner_id IS NULL
        """, (super_admin_id,))
        conn.execute("""
            UPDATE students
            SET owner_id = ?
            WHERE owner_id IS NULL
        """, (super_admin_id,))

        conn.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'events_owner_id_fkey'
                      AND conrelid = 'events'::regclass
                ) THEN
                    ALTER TABLE events
                    ADD CONSTRAINT events_owner_id_fkey
                    FOREIGN KEY (owner_id) REFERENCES users(id);
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'students_owner_id_fkey'
                      AND conrelid = 'students'::regclass
                ) THEN
                    ALTER TABLE students
                    ADD CONSTRAINT students_owner_id_fkey
                    FOREIGN KEY (owner_id) REFERENCES users(id);
                END IF;
            END $$;
        """)

        # The original schema had a global unique register number. Replace only
        # constraints that enforce that global uniqueness with owner-scoped
        # uniqueness. Legacy rows have already been assigned to the Super Admin.
        conn.execute("""
            DO $$
            DECLARE
                constraint_record RECORD;
            BEGIN
                FOR constraint_record IN
                    SELECT con.conname
                    FROM pg_constraint con
                    JOIN pg_attribute attr
                      ON attr.attrelid = con.conrelid
                     AND attr.attnum = ANY(con.conkey)
                    WHERE con.conrelid = 'students'::regclass
                      AND con.contype = 'u'
                      AND attr.attname = 'register_number'
                LOOP
                    EXECUTE 'ALTER TABLE students DROP CONSTRAINT ' ||
                            quote_ident(constraint_record.conname);
                END LOOP;
            END $$;
        """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_students_owner_register
            ON students(owner_id, register_number)
            WHERE owner_id IS NOT NULL
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_owner_id ON events(owner_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_students_owner_id ON students(owner_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_attendance_event_id ON attendance(event_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_attendance_student_id ON attendance(student_id)")

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_all_events(owner_id=None, allow_all=False):
    conn = get_db_connection()
    try:
        if allow_all:
            return conn.execute(
                "SELECT * FROM events ORDER BY id DESC"
            ).fetchall()
        return conn.execute(
            "SELECT * FROM events WHERE owner_id = ? ORDER BY id DESC",
            (owner_id,),
        ).fetchall()
    finally:
        conn.close()


def get_event(event_id, owner_id=None, allow_all=False):
    conn = get_db_connection()
    try:
        if allow_all:
            return conn.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
        return conn.execute(
            "SELECT * FROM events WHERE id = ? AND owner_id = ?",
            (event_id, owner_id),
        ).fetchone()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("Neon PostgreSQL database initialized successfully!")
