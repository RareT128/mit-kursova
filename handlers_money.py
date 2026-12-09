"""Валюти: курси НБУ, конвертація, статистика витрат у гривні."""
from datetime import datetime, timezone

import nbu
from core import route, ApiError, date_str


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


@route("GET", "/rates", "Курси валют НБУ до гривні (з кешем; stale=true, якщо НБУ недоступний)")
def list_rates(ctx):
    data = nbu.get_rates(ctx.db, ctx.server.cfg)
    items = [{"code": c, **v} for c, v in sorted(data["rates"].items())]
    return {"base": "UAH", "stale": data["stale"], "fetched_at": _iso(data["fetched_at"]),
            "count": len(items), "rates": items}


@route("GET", "/rates/<str:code>", "Курс однієї валюти, напр. /rates/USD")
def get_rate(ctx):
    data = nbu.get_rates(ctx.db, ctx.server.cfg)
    code = ctx.params["code"].upper()
    if code not in data["rates"]:
        raise ApiError(404, "Валюту %s не знайдено в курсах НБУ" % code)
    return {"code": code, **data["rates"][code], "base": "UAH",
            "stale": data["stale"], "fetched_at": _iso(data["fetched_at"])}


def _amount(ctx):
    raw = ctx.query.get("amount")
    try:
        amount = float(raw)
    except (TypeError, ValueError):
        raise ApiError(400, "Параметр «amount» має бути числом")
    if not 0 <= amount < 1e12 or amount != amount:
        raise ApiError(400, "Параметр «amount» поза допустимим діапазоном")
    return amount


@route("GET", "/convert", "Конвертація за курсом НБУ: ?amount=100&from=USD&to=UAH")
def convert(ctx):
    amount = _amount(ctx)
    src = (ctx.query.get("from") or "").upper()
    dst = (ctx.query.get("to") or "").upper()
    if not src or not dst:
        raise ApiError(400, "Потрібні параметри «from» і «to»")
    data = nbu.get_rates(ctx.db, ctx.server.cfg)
    for code in (src, dst):
        if code not in data["rates"]:
            raise ApiError(404, "Валюту %s не знайдено в курсах НБУ" % code)
    rates = data["rates"]
    rate = rates[src]["rate"] / rates[dst]["rate"]  # через гривню: from -> UAH -> to
    return {"amount": amount, "from": src, "to": dst, "rate": rate,
            "result": round(amount * rate, 2), "stale": data["stale"],
            "fetched_at": _iso(data["fetched_at"])}


@route("GET", "/stats", "Статистика витрат у гривні за категоріями та місяцями (?from=&to=)")
def stats(ctx):
    where, args = ["owner = ?"], [ctx.owner]
    if ctx.query.get("from"):
        where.append("date >= ?")
        args.append(date_str(ctx.query["from"], "from"))
    if ctx.query.get("to"):
        where.append("date <= ?")
        args.append(date_str(ctx.query["to"], "to"))
    rows = ctx.db.execute(
        "SELECT e.amount, e.currency, e.date, c.name AS category FROM expenses e "
        "LEFT JOIN categories c ON c.id = e.category_id WHERE " + " AND ".join("e." + w for w in where),
        args).fetchall()
    rates, stale = {"UAH": {"rate": 1.0}}, False
    if any(r["currency"] != "UAH" for r in rows):  # до НБУ звертаємось лише за потреби
        data = nbu.get_rates(ctx.db, ctx.server.cfg)
        rates, stale = data["rates"], data["stale"]
    total, by_cat, by_month, unconverted = 0.0, {}, {}, set()
    for r in rows:
        info = rates.get(r["currency"])
        if info is None:
            unconverted.add(r["currency"])  # невідома валюта — не входить до сум
            continue
        uah = r["amount"] * info["rate"]
        total += uah
        cat = r["category"] or "Без категорії"
        by_cat[cat] = by_cat.get(cat, 0.0) + uah
        by_month[r["date"][:7]] = by_month.get(r["date"][:7], 0.0) + uah
    return {
        "currency": "UAH", "count": len(rows), "total": round(total, 2),
        "by_category": [{"category": k, "total": round(v, 2)} for k, v in
                        sorted(by_cat.items(), key=lambda kv: -kv[1])],
        "by_month": [{"month": k, "total": round(v, 2)} for k, v in sorted(by_month.items())],
        "rates_stale": stale, "unconverted_currencies": sorted(unconverted),
    }
