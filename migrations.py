"""
Безопасные миграции базы данных портала ТХ 26-3.
Ни одна миграция не удаляет и не очищает существующие пользовательские данные.
"""
import sqlite3
from datetime import datetime


def _ensure_migrations_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
    """)


def _column_exists(conn, table, column):
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    return column in cols


def _migration_001_base_tables(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        status TEXT DEFAULT 'Участник группы',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS schedule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        subject TEXT NOT NULL,
        issue_date TEXT NOT NULL,
        due_date TEXT DEFAULT '',
        description TEXT DEFAULT '',
        teacher TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'новое задание',
        author_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (author_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        subject TEXT NOT NULL,
        description TEXT DEFAULT '',
        author_id INTEGER NOT NULL,
        downloads INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY (author_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        urgency TEXT NOT NULL DEFAULT 'normal',
        pinned INTEGER NOT NULL DEFAULT 0,
        expires_at TEXT DEFAULT '',
        author_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (author_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS attachments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL,
        original_name TEXT NOT NULL,
        stored_name TEXT NOT NULL,
        mime_type TEXT DEFAULT 'application/octet-stream',
        size_bytes INTEGER DEFAULT 0,
        uploaded_by INTEGER NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT NOT NULL,
        entity_id INTEGER,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL,
        author_id INTEGER NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (author_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)


def _migration_002_audit_and_soft_meta(conn):
    """Добавляет журнал аудита и безопасные индексы без потери данных."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id INTEGER,
            user_id INTEGER,
            details TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    if not _column_exists(conn, "attachments", "sha256"):
        conn.execute("ALTER TABLE attachments ADD COLUMN sha256 TEXT DEFAULT ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_attachments_entity ON attachments(entity_type, entity_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_comments_entity ON comments(entity_type, entity_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_schedule_day ON schedule(day_of_week, pair_num)")


MIGRATIONS = [
    ("001_base_tables", _migration_001_base_tables),
    ("002_audit_and_soft_meta", _migration_002_audit_and_soft_meta),
]


def run_migrations(conn):
    _ensure_migrations_table(conn)
    applied = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    newly_applied = []
    for version, fn in MIGRATIONS:
        if version not in applied:
            fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, now),
            )
            newly_applied.append(version)
    conn.commit()
    return newly_applied
