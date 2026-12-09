"""Службові ендпоінти (публічні, без ключа)."""
from core import route


@route("GET", "/health", "Перевірка, що сервіс працює", public=True)
def health(ctx):
    return {"status": "ok"}
