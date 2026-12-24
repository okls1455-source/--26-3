"""
Адаптер базы данных: автоматически использует PostgreSQL (Supabase) с пулом соединений,
если задана переменная DATABASE_URL, иначе локальный SQLite (portal.db).
"""
import os
import sqlite3

DATABASE_URL = (os.environ.get("DATABASE_URL") or "").strip()
IS_POSTGRES = DATABASE_URL.startswith("postgres://") or DATABASE_URL.startswith("postgresql://")

_PG_POOL = None
if IS_POSTGRES:
    import psycopg2
    import psycopg2.extras
    from psycopg2.pool import ThreadedConnectionPool


def _get_pool():
    global _PG_POOL
    if _PG_POOL is None:
        url = DATABASE_URL
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        _PG_POOL = ThreadedConnectionPool(minconn=1, maxconn=6, dsn=url, sslmode="require")
    return _PG_POOL


class _HybridRow(dict):
    """Поддерживает доступ и по имени (row['col']), и по индексу (row[0]), как sqlite3.Row."""
    def __init__(self, data):
        super().__init__(data)
        self._values = list(data.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _wrap_row(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return _HybridRow(row)
    return row


class _PgCursorWrapper:
    def __init__(self, cur, lastrowid=None):
        self._cur = cur
        self.lastrowid = lastrowid

    def fetchone(self):
        return _wrap_row(self._cur.fetchone())

    def fetchall(self):
        return [_wrap_row(r) for r in self._cur.fetchall()]


class _PgConnWrapper:
    def __init__(self, raw_conn, from_pool=False):
        self._conn = raw_conn
        self._from_pool = from_pool

    def _adapt_sql(self, sql):
        sql = sql.replace("?", "%s")
        if "INSERT OR IGNORE" in sql:
            sql = sql.replace("INSERT OR IGNORE", "INSERT") + " ON CONFLICT DO NOTHING"
        if "INSERT OR REPLACE INTO settings" in sql:
            sql = (
                "INSERT INTO settings (key, value) VALUES (%s, %s) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"
            )
        return sql

    def execute(self, sql, params=()):
        adapted = self._adapt_sql(sql)
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        is_insert = adapted.lstrip().upper().startswith("INSERT ") and "RETURNING " not in adapted.upper() and "ON CONFLICT" not in adapted.upper()
        if is_insert and any(t in adapted.lower() for t in (
            "into users ", "into schedule ", "into homework ", "into materials ",
            "into announcements ", "into attachments ", "into notifications ",
            "into comments ", "into audit_log "
        )):
            cur.execute(adapted.rstrip(";") + " RETURNING id", params)
            row = cur.fetchone()
            return _PgCursorWrapper(cur, lastrowid=row["id"] if row else None)
        cur.execute(adapted, params)
        return _PgCursorWrapper(cur)

    def executescript(self, script):
        cur = self._conn.cursor()
        cur.execute(script)

    def commit(self):
        self._conn.commit()

    def close(self):
        if self._from_pool and _PG_POOL is not None:
            try:
                self._conn.rollback()
                _PG_POOL.putconn(self._conn)
                return
            except Exception:
                pass
        try:
            self._conn.close()
        except Exception:
            pass


def connect_db(sqlite_path):
    if IS_POSTGRES:
        try:
            pool = _get_pool()
            raw = pool.getconn()
            try:
                if raw.closed:
                    raise RuntimeError("closed")
                with raw.cursor() as chk:
                    chk.execute("SELECT 1")
            except Exception:
                try:
                    pool.putconn(raw, close=True)
                except Exception:
                    pass
                url = DATABASE_URL
                if url.startswith("postgres://"):
                    url = "postgresql://" + url[len("postgres://"):]
                raw = psycopg2.connect(url, sslmode="require")
                return _PgConnWrapper(raw, from_pool=False)
            return _PgConnWrapper(raw, from_pool=True)
        except Exception:
            url = DATABASE_URL
            if url.startswith("postgres://"):
                url = "postgresql://" + url[len("postgres://"):]
            raw = psycopg2.connect(url, sslmode="require")
            return _PgConnWrapper(raw, from_pool=False)
    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_postgres_schema(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version TEXT PRIMARY KEY,
        applied_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        status TEXT DEFAULT 'Участник группы',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS schedule (
        id SERIAL PRIMARY KEY,
        day_of_week INTEGER NOT NULL,
        pair_num INTEGER NOT NULL,
        time_range TEXT NOT NULL,
        week_type TEXT NOT NULL,
        subject TEXT NOT NULL,
        teacher TEXT DEFAULT '',
        room TEXT DEFAULT '',
        campus TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS homework (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        subject TEXT NOT NULL,
        issue_date TEXT NOT NULL,
        due_date TEXT DEFAULT '',
        description TEXT DEFAULT '',
        teacher TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'новое задание',
        author_id INTEGER NOT NULL REFERENCES users(id),
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS materials (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        subject TEXT NOT NULL,
        description TEXT DEFAULT '',
        author_id INTEGER NOT NULL REFERENCES users(id),
        downloads INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS announcements (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        urgency TEXT NOT NULL DEFAULT 'normal',
        pinned INTEGER NOT NULL DEFAULT 0,
        expires_at TEXT DEFAULT '',
        author_id INTEGER NOT NULL REFERENCES users(id),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS attachments (
        id SERIAL PRIMARY KEY,
        entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL,
        original_name TEXT NOT NULL,
        stored_name TEXT NOT NULL,
        mime_type TEXT DEFAULT 'application/octet-stream',
        size_bytes INTEGER DEFAULT 0,
        sha256 TEXT DEFAULT '',
        uploaded_by INTEGER NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT NOT NULL,
        entity_id INTEGER,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS comments (
        id SERIAL PRIMARY KEY,
        entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL,
        author_id INTEGER NOT NULL REFERENCES users(id),
        body TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS audit_log (
        id SERIAL PRIMARY KEY,
        action TEXT NOT NULL,
        entity_type TEXT NOT NULL,
        entity_id INTEGER,
        user_id INTEGER,
        details TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS polls (
        id SERIAL PRIMARY KEY,
        question TEXT NOT NULL,
        options_json TEXT NOT NULL,
        author_id INTEGER NOT NULL REFERENCES users(id),
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS poll_votes (
        id SERIAL PRIMARY KEY,
        poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id),
        option_index INTEGER NOT NULL,
        UNIQUE(poll_id, user_id)
    );
    """)
    conn.commit()
