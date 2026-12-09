"""Конфігурація сервісу: усе береться зі змінних оточення з розумними типовими значеннями."""
import os
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass
class Config:
    host: str = "127.0.0.1"          # слухаємо лише локально, назовні дивиться Nginx
    port: int = 5001
    db_path: str = os.path.join(BASE_DIR, "kursova.db")
    # зовнішнє джерело: відкрите API курсів НБУ
    # Старий шлях NBUStatService/v1/statdir/exchange?json нині віддає 404, тому беремо
    # чинний ендпоінт того самого відкритого API НБУ (формат відповіді майже такий самий).
    nbu_url: str = "https://bank.gov.ua/NBU_Exchange/exchange_site?json"
    nbu_ttl: int = 3600              # скільки секунд курси вважаються свіжими
    nbu_timeout: float = 5.0         # короткий тайм-аут запиту до НБУ
    rate_limit: int = 60             # макс. запитів на один ключ ...
    rate_window: int = 60            # ... за це вікно (секунди)


def from_env():
    d = Config()
    return Config(
        host=os.environ.get("HOST", d.host),
        port=int(os.environ.get("PORT", d.port)),
        db_path=os.environ.get("DB_PATH", d.db_path),
        nbu_url=os.environ.get("NBU_URL", d.nbu_url),
        nbu_ttl=int(os.environ.get("NBU_TTL", d.nbu_ttl)),
        nbu_timeout=float(os.environ.get("NBU_TIMEOUT", d.nbu_timeout)),
        rate_limit=int(os.environ.get("RATE_LIMIT", d.rate_limit)),
        rate_window=int(os.environ.get("RATE_WINDOW", d.rate_window)),
    )
