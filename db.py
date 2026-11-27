"""SQLite lifecycle; each request gets a foreign-key-enabled connection."""
import sqlite3
from pathlib import Path
from flask import current_app, g


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


def close_db(error=None):
    connection = g.pop('db', None)
    if connection is not None:
        connection.close()


def init_db():
    Path(current_app.config['DATABASE']).parent.mkdir(parents=True, exist_ok=True)
    connection = get_db()
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL, password_hash TEXT NOT NULL, auth_version INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL REFERENCES users(id),
            title TEXT NOT NULL, price REAL NOT NULL, budget REAL,
            purpose TEXT NOT NULL, reason TEXT NOT NULL, alternatives TEXT NOT NULL,
            category TEXT NOT NULL, starting_stance TEXT NOT NULL DEFAULT 'unrecorded',
            status TEXT NOT NULL DEFAULT 'considering',
            decision_reason TEXT NOT NULL DEFAULT '', feedback TEXT NOT NULL DEFAULT '',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            author_id INTEGER NOT NULL REFERENCES users(id),
            body TEXT NOT NULL, stance TEXT NOT NULL, experience TEXT NOT NULL,
            helpful INTEGER NOT NULL DEFAULT 0, is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            parent_id INTEGER REFERENCES comments(id) ON DELETE SET NULL,
            sticker TEXT
        );
        CREATE INDEX IF NOT EXISTS comments_post ON comments(post_id);
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS auth_attempts (
            key TEXT PRIMARY KEY, window INTEGER NOT NULL, count INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS password_resets (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            code_hash TEXT NOT NULL, expires_at INTEGER NOT NULL
        );
    ''')
    community = current_app.config['COMMUNITY_MODE']
    mode = 'community' if community else 'demo'
    with connection:
        connection.execute('BEGIN IMMEDIATE')
        stored = connection.execute("SELECT value FROM app_settings WHERE key='mode'").fetchone()
        if stored and stored['value'] != mode:
            raise ValueError('Wrong database mode. Use a separate database for the community.')
        if not stored:
            # Legacy databases predate the mode marker and belong to the demo.
            if community and connection.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise ValueError('Wrong database mode. Use a fresh database for the community.')
            connection.execute("INSERT INTO app_settings VALUES ('mode', ?)", (mode,))
        connection.execute('''CREATE TABLE IF NOT EXISTS purchase_trials (
            post_id INTEGER PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            plan TEXT NOT NULL, expected INTEGER NOT NULL CHECK (expected BETWEEN 1 AND 999),
            actual INTEGER CHECK (actual BETWEEN 0 AND 999), note TEXT NOT NULL DEFAULT '',
            source_comment_id INTEGER REFERENCES comments(id) ON DELETE SET NULL
        )''')
        columns = {row['name'] for row in connection.execute('PRAGMA table_info(users)')}
        if 'auth_version' not in columns:
            connection.execute('ALTER TABLE users ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0')
        comment_columns = {row['name'] for row in connection.execute('PRAGMA table_info(comments)')}
        if 'parent_id' not in comment_columns:
            connection.execute('ALTER TABLE comments ADD COLUMN parent_id INTEGER REFERENCES comments(id) ON DELETE SET NULL')
        if 'sticker' not in comment_columns:
            connection.execute('ALTER TABLE comments ADD COLUMN sticker TEXT')
        connection.execute('CREATE INDEX IF NOT EXISTS comments_parent ON comments(parent_id)')
        post_columns = {row['name'] for row in connection.execute('PRAGMA table_info(posts)')}
        if 'review_on' not in post_columns:
            connection.execute('ALTER TABLE posts ADD COLUMN review_on TEXT')
        if 'starting_stance' not in post_columns:
            connection.execute("ALTER TABLE posts ADD COLUMN starting_stance TEXT NOT NULL DEFAULT 'unrecorded'")
    if not community:
        from seed import seed_database
        seed_database(connection)
        # Every identity in this mode is a shared demonstration identity.
        with connection:
            connection.execute('UPDATE posts SET is_demo=1 WHERE is_demo=0')
            connection.execute('UPDATE comments SET is_demo=1 WHERE is_demo=0')
