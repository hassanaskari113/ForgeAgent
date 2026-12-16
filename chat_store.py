# chat_store.py
import sqlite3
from datetime import datetime, timezone

import registry

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, title TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, conversation_id TEXT, role TEXT, content TEXT,
  created_at TEXT,
  FOREIGN KEY (conversation_id) REFERENCES conversations(id)
    ON DELETE CASCADE);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or registry.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite ignores FKs unless asked
    conn.executescript(SCHEMA)
    return conn


def create_conversation(conv_id, title, db_path=None):
    with _conn(db_path) as c:
        c.execute(
            "INSERT OR IGNORE INTO conversations VALUES (?,?,?,?)",
            (conv_id, title, _now(), _now()),
        )


def add_message(conv_id, role, content, db_path=None):
    with _conn(db_path) as c:
        c.execute(
            "INSERT INTO messages (conversation_id, role, content, created_at) "
            "VALUES (?,?,?,?)",
            (conv_id, role, content, _now()),
        )
        c.execute("UPDATE conversations SET updated_at=? WHERE id=?", (_now(), conv_id))


def list_conversations(db_path=None) -> list[dict]:
    with _conn(db_path) as c:
        rows = c.execute(
            "SELECT id, title, updated_at FROM conversations ORDER BY updated_at DESC"
        )
        return [dict(r) for r in rows]


def get_messages(conv_id, db_path=None) -> list[dict]:
    with _conn(db_path) as c:
        rows = c.execute(
            "SELECT role, content, created_at FROM messages "
            "WHERE conversation_id=? ORDER BY id",
            (conv_id,),
        )
        return [dict(r) for r in rows]


def rename_conversation(conv_id, title, db_path=None) -> bool:
    with _conn(db_path) as c:
        cur = c.execute("UPDATE conversations SET title=? WHERE id=?", (title, conv_id))
        return cur.rowcount > 0


def delete_conversation(conv_id, db_path=None) -> bool:
    with _conn(db_path) as c:
        cur = c.execute("DELETE FROM conversations WHERE id=?", (conv_id,))
        return cur.rowcount > 0
