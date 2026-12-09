"""Перегляд власного журналу запитів."""
from core import route, int_arg


@route("GET", "/logs", "Мій журнал запитів: ключ, час, метод, шлях, статус (?limit=50&offset=0)")
def my_logs(ctx):
    limit = int_arg(ctx.query, "limit", 50, 1, 500)
    offset = int_arg(ctx.query, "offset", 0, 0, 10**9)
    rows = ctx.db.execute("SELECT id, key_id, ts, method, path, status FROM request_log "
                          "WHERE key_id = ? ORDER BY id DESC LIMIT ? OFFSET ?",
                          (ctx.key_id, limit, offset)).fetchall()
    total = ctx.db.execute("SELECT COUNT(*) FROM request_log WHERE key_id = ?", (ctx.key_id,)).fetchone()[0]
    return {"items": [dict(r) for r in rows], "total": total, "limit": limit, "offset": offset}
