"""Конфігурація сервісу: усе береться зі змінних оточення з розумними типовими значеннями."""
import os
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass
class Config:
    host: str = "127.0.0.1"          # слухаємо лише локально, назовні дивиться Nginx
    port: int = 5001
    db_path: str = os.path.join(BASE_DIR, "kursova.db")


def from_env():
    d = Config()
    return Config(
        host=os.environ.get("HOST", d.host),
        port=int(os.environ.get("PORT", d.port)),
        db_path=os.environ.get("DB_PATH", d.db_path),
    )
