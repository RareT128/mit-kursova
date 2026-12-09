"""Робота з SQLite: схема та підключення."""
import sqlite3
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    owner INTEGER NOT NULL,
    name  TEXT NOT NULL,
    UNIQUE (owner, name)
);
"""


def connect(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path):
    with closing(connect(path)) as conn:
        conn.executescript(SCHEMA)
        conn.commit()
