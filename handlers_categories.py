"""CRUD категорій витрат (дані кожного власника ізольовані)."""
import sqlite3

from core import route, ApiError, str_field


def _get(ctx, cid):
    row = ctx.db.execute("SELECT id, name FROM categories WHERE id = ? AND owner = ?",
                         (cid, ctx.owner)).fetchone()
    if not row:
        raise ApiError(404, "Категорію не знайдено")
    return dict(row)


@route("GET", "/categories", "Список категорій")
def list_categories(ctx):
    rows = ctx.db.execute("SELECT id, name FROM categories WHERE owner = ? ORDER BY name",
                          (ctx.owner,)).fetchall()
    return {"items": [dict(r) for r in rows]}


@route("POST", "/categories", "Створити категорію (JSON: name)")
def create_category(ctx):
    name = str_field(ctx.body, "name", 50)
    try:
        cur = ctx.db.execute("INSERT INTO categories (owner, name) VALUES (?, ?)", (ctx.owner, name))
    except sqlite3.IntegrityError:
        raise ApiError(409, "Категорія з такою назвою вже існує")
    return 201, {"id": cur.lastrowid, "name": name}


@route("GET", "/categories/<int:id>", "Одна категорія за id")
def get_category(ctx):
    return _get(ctx, ctx.params["id"])


@route("PUT", "/categories/<int:id>", "Перейменувати категорію (JSON: name)")
def update_category(ctx):
    cid = ctx.params["id"]
    _get(ctx, cid)
    name = str_field(ctx.body, "name", 50)
    try:
        ctx.db.execute("UPDATE categories SET name = ? WHERE id = ? AND owner = ?", (name, cid, ctx.owner))
    except sqlite3.IntegrityError:
        raise ApiError(409, "Категорія з такою назвою вже існує")
    return {"id": cid, "name": name}


@route("DELETE", "/categories/<int:id>", "Видалити категорію (витрати лишаються без категорії)")
def delete_category(ctx):
    cid = ctx.params["id"]
    _get(ctx, cid)
    ctx.db.execute("DELETE FROM categories WHERE id = ? AND owner = ?", (cid, ctx.owner))
    return {"deleted": cid}
