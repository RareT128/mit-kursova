"""CRUD витрат із фільтрацією за датою, категорією та валютою."""
import re
from datetime import date, datetime, timezone

from core import route, ApiError, str_field, int_arg, date_str

COLS = "id, category_id, amount, currency, date, note, created_at"
_CUR = re.compile(r"^[A-Z]{3}$")


def _get(ctx, eid):
    row = ctx.db.execute("SELECT %s FROM expenses WHERE id = ? AND owner = ?" % COLS,
                         (eid, ctx.owner)).fetchone()
    if not row:
        raise ApiError(404, "Витрату не знайдено")
    return dict(row)


def _validate(ctx, data):
    """Перевіряє повний набір полів витрати й повертає очищений словник."""
    a = data.get("amount")
    if isinstance(a, bool) or not isinstance(a, (int, float)) or not (0 < a < 1e12):
        raise ApiError(400, "Поле «amount» має бути числом більше 0")
    amount = round(float(a), 2)
    if amount <= 0:
        raise ApiError(400, "Поле «amount» замале")
    currency = str_field(data, "currency", 3).upper()
    if not _CUR.match(currency):
        raise ApiError(400, "Поле «currency» — трилітерний код валюти, напр. UAH")
    cid = data.get("category_id")
    if cid is not None:
        if isinstance(cid, bool) or not isinstance(cid, int):
            raise ApiError(400, "Поле «category_id» має бути цілим числом або null")
        if not ctx.db.execute("SELECT 1 FROM categories WHERE id = ? AND owner = ?",
                              (cid, ctx.owner)).fetchone():
            raise ApiError(400, "Категорію не знайдено")
    return {
        "amount": amount, "currency": currency, "category_id": cid,
        "date": date_str(data.get("date"), "date"),
        "note": str_field(data, "note", 500, required=False, default=""),
    }


@route("GET", "/expenses", "Список витрат (фільтри: from, to, category_id, currency; limit, offset)")
def list_expenses(ctx):
    q = ctx.query
    where, args = ["owner = ?"], [ctx.owner]
    if q.get("from"):
        where.append("date >= ?")
        args.append(date_str(q["from"], "from"))
    if q.get("to"):
        where.append("date <= ?")
        args.append(date_str(q["to"], "to"))
    if q.get("category_id"):
        where.append("category_id = ?")
        args.append(int_arg(q, "category_id", None, 1, 2**62))
    if q.get("currency"):
        where.append("currency = ?")
        args.append(q["currency"].upper())
    limit = int_arg(q, "limit", 50, 1, 200)
    offset = int_arg(q, "offset", 0, 0, 10**9)
    cond = " AND ".join(where)
    total = ctx.db.execute("SELECT COUNT(*) FROM expenses WHERE " + cond, args).fetchone()[0]
    rows = ctx.db.execute("SELECT %s FROM expenses WHERE %s ORDER BY date DESC, id DESC LIMIT ? OFFSET ?"
                          % (COLS, cond), args + [limit, offset]).fetchall()
    return {"items": [dict(r) for r in rows], "total": total, "limit": limit, "offset": offset}


@route("POST", "/expenses", "Додати витрату (JSON: amount, currency, category_id, date, note)")
def create_expense(ctx):
    data = {"currency": "UAH", "category_id": None, "date": date.today().isoformat(), "note": ""}
    data.update(ctx.body)
    v = _validate(ctx, data)
    cur = ctx.db.execute(
        "INSERT INTO expenses (owner, category_id, amount, currency, date, note, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (ctx.owner, v["category_id"], v["amount"], v["currency"], v["date"], v["note"],
         datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return 201, _get(ctx, cur.lastrowid)


@route("GET", "/expenses/<int:id>", "Одна витрата за id")
def get_expense(ctx):
    return _get(ctx, ctx.params["id"])


@route("PUT", "/expenses/<int:id>", "Змінити витрату (передайте лише поля, що змінюються)")
def update_expense(ctx):
    eid = ctx.params["id"]
    data = _get(ctx, eid)
    data.update(ctx.body)
    v = _validate(ctx, data)
    ctx.db.execute("UPDATE expenses SET category_id=?, amount=?, currency=?, date=?, note=? "
                   "WHERE id = ? AND owner = ?",
                   (v["category_id"], v["amount"], v["currency"], v["date"], v["note"], eid, ctx.owner))
    return _get(ctx, eid)


@route("DELETE", "/expenses/<int:id>", "Видалити витрату")
def delete_expense(ctx):
    eid = ctx.params["id"]
    _get(ctx, eid)
    ctx.db.execute("DELETE FROM expenses WHERE id = ? AND owner = ?", (eid, ctx.owner))
    return {"deleted": eid}
