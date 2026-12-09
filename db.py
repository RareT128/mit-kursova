"""Робота з SQLite: схема та підключення."""
import sqlite3
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    key_hash   TEXT NOT NULL UNIQUE,   -- SHA-256 від ключа; сам ключ не зберігається
    created_at TEXT NOT NULL
);

-- кеш курсів НБУ: скільки гривень коштує одна одиниця валюти
CREATE TABLE IF NOT EXISTS rates (
    code          TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    rate          REAL NOT NULL,
    exchange_date TEXT NOT NULL,
    fetched_at    REAL NOT NULL      -- unix-час отримання від НБУ
);

-- журнал запитів: хто (ключ), коли, метод, шлях, статус відповіді
CREATE TABLE IF NOT EXISTS request_log (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id INTEGER NOT NULL,
    ts     TEXT NOT NULL,
    method TEXT NOT NULL,
    path   TEXT NOT NULL,
    status INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_log_key ON request_log (key_id, id);

CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    owner INTEGER NOT NULL,
    name  TEXT NOT NULL,
    UNIQUE (owner, name)
);

CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner       INTEGER NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    amount      REAL NOT NULL,
    currency    TEXT NOT NULL DEFAULT 'UAH',
    date        TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expenses_owner_date ON expenses (owner, date);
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
