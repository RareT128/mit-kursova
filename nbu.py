"""Зовнішнє джерело даних: курси валют НБУ з кешем у SQLite.

Логіка get_rates:
  1. кеш свіжий (молодший за NBU_TTL)  -> віддаємо кеш;
  2. інакше пробуємо НБУ з коротким тайм-аутом -> оновлюємо кеш;
  3. НБУ недоступний, але кеш є        -> віддаємо старий кеш із прапорцем stale=true;
  4. НБУ недоступний і кешу немає      -> 503.
"""
import json
import time
import urllib.request

from core import ApiError


def fetch_remote(url, timeout):
    """Один HTTP-запит до НБУ. Винесено окремо, щоб у тестах його можна було підмінити."""
    req = urllib.request.Request(url, headers={"User-Agent": "gamanets-coursework/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse(items):
    """Витягає з відповіді НБУ (список об'єктів) лише коректні записи."""
    out = []
    for it in items:
        try:
            code = str(it["cc"]).upper()
            # курс за 1 одиницю: НБУ дає rate_per_unit, а для деяких валют rate — за 10/100 одиниць
            rate = float(it["rate_per_unit"]) if it.get("rate_per_unit") else float(it["rate"]) / float(it.get("units") or 1)
            if len(code) == 3 and rate > 0:
                out.append((code, str(it.get("txt", code)), rate, str(it.get("exchangedate", ""))))
        except (KeyError, TypeError, ValueError):
            continue
    if not out:
        raise ValueError("порожня або некоректна відповідь НБУ")
    return out


def _load_cache(db):
    rows = db.execute("SELECT code, name, rate, exchange_date, fetched_at FROM rates").fetchall()
    return rows


def get_rates(db, cfg):
    """Повертає {"rates": {код: {name, rate, date}}, "stale": bool, "fetched_at": unix-час}."""
    cached = _load_cache(db)
    fetched_at = max((r["fetched_at"] for r in cached), default=0)
    stale = False
    if not cached or time.time() - fetched_at >= cfg.nbu_ttl:
        try:
            items = _parse(fetch_remote(cfg.nbu_url, cfg.nbu_timeout))
            fetched_at = time.time()
            db.execute("DELETE FROM rates")
            db.executemany("INSERT INTO rates (code, name, rate, exchange_date, fetched_at) "
                           "VALUES (?, ?, ?, ?, ?)", [(c, n, r, d, fetched_at) for c, n, r, d in items])
            db.commit()
            cached = _load_cache(db)
        except (OSError, ValueError):  # мережа, тайм-аут, HTTP-помилка, битий JSON
            if not cached:
                raise ApiError(503, "Курси НБУ недоступні, а локального кешу ще немає")
            stale = True
    rates = {r["code"]: {"name": r["name"], "rate": r["rate"], "date": r["exchange_date"]} for r in cached}
    rates["UAH"] = {"name": "Українська гривня", "rate": 1.0, "date": rates.get("USD", {}).get("date", "")}
    return {"rates": rates, "stale": stale, "fetched_at": fetched_at}
