import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "tryon.db"

def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    return db

def init_db():
    db = get_connection()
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
    db.commit()
    db.close()
    print("Database initialized")

if __name__ == "__main__":
    init_db()
