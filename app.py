#!/usr/bin/env python3
"""«Гаманець» — API обліку витрат (лише стандартна бібліотека Python).

Запуск:  python3 app.py
"""
import json
import sys
from datetime import datetime, timezone
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

import auth
import config
import core
import db
from core import ApiError, Ctx, Raw

import ratelimit
import handlers_service  # noqa: F401  (імпорт реєструє маршрути)
import handlers_categories  # noqa: F401
import handlers_expenses  # noqa: F401
import handlers_money  # noqa: F401
import handlers_logs  # noqa: F401

MAX_BODY = 1024 * 1024  # 1 МБ

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "X-API-Key, Content-Type",
    "Access-Control-Expose-Headers": "Retry-After, X-RateLimit-Limit, X-RateLimit-Remaining",
    "Access-Control-Max-Age": "86400",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Gamanets/1.0"

    def log_message(self, fmt, *args):  # вимикаємо стандартний шум у stderr
        pass

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def do_OPTIONS(self):
        self._dispatch("OPTIONS")

    # ---------- основний конвеєр ----------
    def _dispatch(self, method):
        status, payload, headers = 500, {"error": "Внутрішня помилка"}, {}
        ctx = None
        try:
            raw_body = self._read_body()
            parts = urlsplit(self.path)
            path = parts.path
            if len(path) > 1:
                path = path.rstrip("/")
            if method == "OPTIONS":  # CORS preflight
                self._send(204, None, {})
                return
            query = {k: v[0] for k, v in parse_qs(parts.query).items()}
            route, params = core.find_route(method, path)
            ctx = Ctx(server=self.server, method=method, path=path, query=query, params=params,
                      headers=self.headers)
            ctx.db = db.connect(self.server.cfg.db_path)
            if not route["public"]:
                auth.authenticate(ctx)  # 401, якщо ключа немає або він хибний
                remaining = self.server.limiter.check(ctx.key_id)  # 429, якщо перевищено ліміт
                headers = {"X-RateLimit-Limit": str(self.server.cfg.rate_limit),
                           "X-RateLimit-Remaining": str(remaining)}
            if method in ("POST", "PUT"):
                ctx.body = self._parse_json(raw_body)
            result = route["func"](ctx)
            if isinstance(result, tuple):
                status, payload = result
            else:
                status, payload = 200, result
            ctx.db.commit()
        except ApiError as e:
            status, payload = e.status, {"error": e.message}
            headers = {**headers, **e.headers}
        except Exception:
            traceback.print_exc(file=sys.stderr)
        finally:
            if ctx is not None and ctx.db is not None:
                if ctx.key_id is not None:  # логуємо лише запити з розпізнаним ключем
                    self._log(ctx, status)
                ctx.db.close()
        self._send(status, payload, headers)

    @staticmethod
    def _log(ctx, status):
        try:
            ctx.db.execute("INSERT INTO request_log (key_id, ts, method, path, status) VALUES (?, ?, ?, ?, ?)",
                           (ctx.key_id, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            ctx.method, ctx.path, status))
            ctx.db.commit()
        except Exception:  # збій логування не повинен ламати відповідь
            traceback.print_exc(file=sys.stderr)

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self.close_connection = True
            raise ApiError(413, "Тіло запиту задовге")
        return self.rfile.read(length) if length else b""

    @staticmethod
    def _parse_json(raw):
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "Некоректний JSON")
        if not isinstance(data, dict):
            raise ApiError(400, "Очікується JSON-об'єкт")
        return data

    def _send(self, status, payload, headers):
        if isinstance(payload, Raw):
            body, ctype = payload.body, payload.content_type
        elif payload is None:
            body, ctype = b"", None
        else:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            ctype = "application/json; charset=utf-8"
        self.send_response(status)
        if ctype:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in {**CORS_HEADERS, **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)


def make_server(cfg):
    """Створює HTTP-сервер (без запуску). Використовується і в тестах."""
    db.init_db(cfg.db_path)
    srv = ThreadingHTTPServer((cfg.host, cfg.port), Handler)
    srv.daemon_threads = True
    srv.cfg = cfg
    srv.limiter = ratelimit.RateLimiter(cfg.rate_limit, cfg.rate_window)
    return srv


def cli(argv, cfg):
    """Керування ключами: create-key <name> | list-keys."""
    db.init_db(cfg.db_path)
    if argv[1] == "create-key":
        if len(argv) != 3:
            print("Використання: python3 app.py create-key <ім'я>")
            return 2
        key = auth.create_key(cfg.db_path, argv[2])
        print("Новий ключ API для «%s» (показано лише один раз, збережіть його):" % argv[2])
        print(key)
    else:
        for row in auth.list_keys(cfg.db_path):
            print("%d	%s	%s" % (row["id"], row["name"], row["created_at"]))
    return 0


def main(argv):
    cfg = config.from_env()
    if len(argv) >= 2 and argv[1] in ("create-key", "list-keys"):
        return cli(argv, cfg)
    srv = make_server(cfg)
    print("Гаманець API слухає на http://%s:%d" % (cfg.host, srv.server_address[1]))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
