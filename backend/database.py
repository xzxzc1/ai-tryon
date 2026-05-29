"""Database layer - PostgreSQL on cloud, SQLite fallback for local dev."""
import os
from pathlib import Path

DATABASE_URL = os.getenv("DATABASE_URL", "")


class _PGWrapper:
    """Wraps psycopg2 connection to provide SQLite-compatible execute()/commit()/close() API."""
    
    def __init__(self, conn, cur):
        self._conn = conn
        self._cur = cur
    
    def execute(self, sql, params=None):
        if params is not None:
            self._cur.execute(sql, params)
        else:
            self._cur.execute(sql)
        return self._cur
    
    def commit(self):
        self._conn.commit()
    
    def close(self):
        self._cur.close()
        self._conn.close()


def get_connection():
    """Return a DB connection. PostgreSQL when DATABASE_URL is set, SQLite otherwise."""
    if not DATABASE_URL:
        # Fallback to SQLite for local development
        import sqlite3
        DB_PATH = Path(__file__).resolve().parent.parent / "data" / "tryon.db"
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(DB_PATH))
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    import psycopg2
    import psycopg2.extras
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    cur = conn.cursor()
    return _PGWrapper(conn, cur)


def init_db():
    """Initialize database tables (idempotent)."""
    db = get_connection()

    if not DATABASE_URL:
        # SQLite path (local dev)
        import sqlite3
        SQL = """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL, nickname TEXT DEFAULT '',
                gender TEXT DEFAULT '', height REAL DEFAULT 0,
                weight REAL DEFAULT 0, bust REAL DEFAULT 0,
                waist REAL DEFAULT 0, hip REAL DEFAULT 0,
                style_prefs TEXT DEFAULT '[]', avatar_url TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS user_sessions (
                token TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS avatars (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                view TEXT NOT NULL, image_path TEXT NOT NULL,
                is_ai BOOLEAN DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS outfits (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                name TEXT DEFAULT '', items TEXT DEFAULT '[]',
                preview_path TEXT DEFAULT '', scene TEXT DEFAULT '',
                is_public BOOLEAN DEFAULT 0, likes_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS feed_posts (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                outfit_id TEXT, caption TEXT DEFAULT '',
                image_path TEXT DEFAULT '', likes_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS post_likes (
                post_id TEXT NOT NULL, user_id TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                PRIMARY KEY (post_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS recommendations (
                id TEXT PRIMARY KEY, title TEXT NOT NULL,
                description TEXT DEFAULT '', image_path TEXT DEFAULT '',
                category TEXT DEFAULT '', tags TEXT DEFAULT '[]',
                season TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS styling_requests (
                id TEXT PRIMARY KEY, requester_id TEXT NOT NULL,
                stylist_id TEXT, outfit_id TEXT,
                description TEXT DEFAULT '', status TEXT DEFAULT 'open',
                reward TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (requester_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS scenes (
                id TEXT PRIMARY KEY, name TEXT NOT NULL,
                image_path TEXT NOT NULL, category TEXT DEFAULT ''
            );
        """
        db.executescript(SQL)
    else:
        # PostgreSQL path (cloud)
        db._cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id VARCHAR(32) PRIMARY KEY, username VARCHAR(100) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL, nickname VARCHAR(100) DEFAULT '',
                gender VARCHAR(20) DEFAULT '', height DOUBLE PRECISION DEFAULT 0,
                weight DOUBLE PRECISION DEFAULT 0, bust DOUBLE PRECISION DEFAULT 0,
                waist DOUBLE PRECISION DEFAULT 0, hip DOUBLE PRECISION DEFAULT 0,
                style_prefs TEXT DEFAULT '[]', avatar_url TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS user_sessions (
                token VARCHAR(64) PRIMARY KEY, user_id VARCHAR(32) NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS avatars (
                id VARCHAR(32) PRIMARY KEY, user_id VARCHAR(32) NOT NULL,
                view VARCHAR(20) NOT NULL, image_path TEXT NOT NULL,
                is_ai BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT NOW(),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS outfits (
                id VARCHAR(32) PRIMARY KEY, user_id VARCHAR(32) NOT NULL,
                name VARCHAR(200) DEFAULT '', items TEXT DEFAULT '[]',
                preview_path TEXT DEFAULT '', scene VARCHAR(100) DEFAULT '',
                is_public BOOLEAN DEFAULT FALSE, likes_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT NOW(),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS feed_posts (
                id VARCHAR(32) PRIMARY KEY, user_id VARCHAR(32) NOT NULL,
                outfit_id VARCHAR(32), caption TEXT DEFAULT '',
                image_path TEXT DEFAULT '', likes_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT NOW(),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS post_likes (
                post_id VARCHAR(32) NOT NULL, user_id VARCHAR(32) NOT NULL,
                created_at TIMESTAMP DEFAULT NOW(),
                PRIMARY KEY (post_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS recommendations (
                id VARCHAR(32) PRIMARY KEY, title VARCHAR(200) NOT NULL,
                description TEXT DEFAULT '', image_path TEXT DEFAULT '',
                category VARCHAR(50) DEFAULT '', tags TEXT DEFAULT '[]',
                season VARCHAR(50) DEFAULT '',
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS styling_requests (
                id VARCHAR(32) PRIMARY KEY, requester_id VARCHAR(32) NOT NULL,
                stylist_id VARCHAR(32), outfit_id VARCHAR(32),
                description TEXT DEFAULT '', status VARCHAR(20) DEFAULT 'open',
                reward TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT NOW(),
                FOREIGN KEY (requester_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS scenes (
                id VARCHAR(32) PRIMARY KEY, name VARCHAR(200) NOT NULL,
                image_path TEXT NOT NULL, category VARCHAR(50) DEFAULT ''
            );
        """)

    db.commit()
    db.close()
    print("Database initialized")


if __name__ == "__main__":
    init_db()
