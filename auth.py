"""Автентифікація за ключем API (заголовок X-API-Key).

У базі лежить лише SHA-256 хеш ключа, тому витік БД не розкриває самі ключі.
Ключ має високу ентропію (256 біт), тому швидкого хешу без «солі» достатньо.
"""
import hashlib
import secrets
from contextlib import closing
from datetime import datetime, timezone

import db
from core import ApiError


def hash_key(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def create_key(db_path, name):
    """Створює ключ і повертає його відкритий текст (єдиний раз)."""
    key = "wk_" + secrets.token_urlsafe(32)
    with closing(db.connect(db_path)) as conn:
        conn.execute("INSERT INTO api_keys (name, key_hash, created_at) VALUES (?, ?, ?)",
                     (name, hash_key(key), datetime.now(timezone.utc).isoformat(timespec="seconds")))
        conn.commit()
    return key


def list_keys(db_path):
    with closing(db.connect(db_path)) as conn:
        return conn.execute("SELECT id, name, created_at FROM api_keys ORDER BY id").fetchall()


def authenticate(ctx):
    """Перевіряє X-API-Key; виставляє ctx.key_id та ctx.owner або кидає 401."""
    key = ctx.headers.get("X-API-Key", "").strip()
    if not key:
        raise ApiError(401, "Потрібен заголовок X-API-Key", {"WWW-Authenticate": "ApiKey"})
    row = ctx.db.execute("SELECT id FROM api_keys WHERE key_hash = ?", (hash_key(key),)).fetchone()
    if not row:
        raise ApiError(401, "Невірний ключ API", {"WWW-Authenticate": "ApiKey"})
    ctx.key_id = ctx.owner = row["id"]
