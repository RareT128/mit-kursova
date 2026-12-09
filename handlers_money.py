"""Валюти: курси НБУ, конвертація, статистика витрат у гривні."""
from datetime import datetime, timezone

import nbu
from core import route, ApiError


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
