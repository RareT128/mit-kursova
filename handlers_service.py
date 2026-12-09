"""Службові ендпоінти (публічні, без ключа): health, version, endpoints, головна сторінка."""
import os
import subprocess

import config
import core
from core import route, Raw

APP_VERSION = "1.0.0"  # статична версія застосунку (змінюється вручну при релізі)


def detect_git_commit(cwd=config.BASE_DIR):
    """Хеш поточного коміту. Визначається автоматично при старті командою
    `git rev-parse --short HEAD` у каталозі застосунку; якщо git/репозиторію немає — "unknown"."""
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=cwd, capture_output=True,
                             text=True, timeout=5, check=True)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


GIT_COMMIT = detect_git_commit()  # один раз при запуску процесу


@route("GET", "/health", "Перевірка, що сервіс працює", public=True)
def health(ctx):
    return {"status": "ok"}


@route("GET", "/version", "Версія застосунку та git-коміт (визначається автоматично)", public=True)
def version(ctx):
    return {"version": APP_VERSION, "git_commit": GIT_COMMIT}


@route("GET", "/endpoints", "Карта всіх ендпоінтів з описами", public=True)
def endpoints(ctx):
    items = [{"method": r["method"], "path": r["path"], "description": r["desc"],
              "auth_required": not r["public"], "service": r["public"]} for r in core.ROUTES]
    return {"count": len(items), "endpoints": items}


@route("GET", "/", "Веб-інтерфейс «Гаманець» (index.html)", public=True)
def index(ctx):
    path = os.path.join(config.BASE_DIR, "index.html")
    try:
        with open(path, "rb") as f:
            return Raw(f.read())
    except OSError:
        return Raw("<h1>Гаманець API</h1><p>index.html не знайдено. Див. /endpoints.</p>".encode("utf-8"))
