"""Ядро: реєстр маршрутів, контекст запиту, помилки API та прості валідатори."""
import re
from dataclasses import dataclass, field
from typing import Any

ROUTES = []  # усі зареєстровані маршрути (з них будується і /endpoints)


class ApiError(Exception):
    """Помилка, яку треба віддати клієнтові як JSON {"error": ...} з потрібним статусом."""

    def __init__(self, status, message, headers=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.headers = headers or {}


@dataclass
class Raw:
    """Відповідь не у форматі JSON (наприклад, HTML-сторінка)."""
    body: bytes
    content_type: str = "text/html; charset=utf-8"


@dataclass
class Ctx:
    """Контекст одного запиту, який отримує кожен обробник."""
    server: Any
    method: str
    path: str
    query: dict
    db: Any = None
    body: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    headers: Any = None     # заголовки запиту
    owner: int = 0          # власник даних (id ключа API)
    key_id: Any = None


_PARAM = re.compile(r"<(int|str):(\w+)>")


def route(method, path, desc, public=False):
    """Декоратор: реєструє обробник. Шлях може містити <int:id> або <str:code>."""
    types = {}

    def conv(m):
        types[m.group(2)] = m.group(1)
        if m.group(1) == "int":
            return "(?P<%s>\\d+)" % m.group(2)
        return "(?P<%s>[^/]+)" % m.group(2)

    regex = re.compile("^" + _PARAM.sub(conv, path) + "$")

    def deco(func):
        ROUTES.append({"method": method, "path": path, "desc": desc,
                       "public": public, "regex": regex, "types": types, "func": func})
        return func
    return deco


def find_route(method, path):
    """Шукає маршрут; 404, якщо шляху немає, 405, якщо шлях є, але метод інший."""
    allowed = []
    for r in ROUTES:
        m = r["regex"].match(path)
        if not m:
            continue
        if r["method"] == method:
            params = {k: (int(v) if r["types"][k] == "int" else v) for k, v in m.groupdict().items()}
            return r, params
        allowed.append(r["method"])
    if allowed:
        raise ApiError(405, "Метод не дозволений", {"Allow": ", ".join(sorted(set(allowed)))})
    raise ApiError(404, "Ресурс не знайдено")


# ---------- валідатори ----------

def str_field(body, name, maxlen, required=True, default=""):
    v = body.get(name, None)
    if v is None:
        if required:
            raise ApiError(400, "Поле «%s» обов'язкове" % name)
        return default
    if not isinstance(v, str):
        raise ApiError(400, "Поле «%s» має бути рядком" % name)
    v = v.strip()
    if required and not v:
        raise ApiError(400, "Поле «%s» не може бути порожнім" % name)
    if len(v) > maxlen:
        raise ApiError(400, "Поле «%s» задовге (макс. %d)" % (name, maxlen))
    return v


def int_arg(query, name, default, lo, hi):
    raw = query.get(name)
    if raw is None or raw == "":
        return default
    try:
        v = int(raw)
    except ValueError:
        raise ApiError(400, "Параметр «%s» має бути цілим числом" % name)
    if not lo <= v <= hi:
        raise ApiError(400, "Параметр «%s» має бути в межах %d..%d" % (name, lo, hi))
    return v


_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def date_str(value, name):
    """Перевіряє дату у форматі РРРР-ММ-ДД, повертає рядок."""
    from datetime import date
    if not isinstance(value, str) or not _DATE.match(value):
        raise ApiError(400, "«%s» має бути датою у форматі РРРР-ММ-ДД" % name)
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ApiError(400, "«%s» — неіснуюча дата" % name)
    return value
