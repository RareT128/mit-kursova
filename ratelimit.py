"""Обмеження частоти запитів для кожного ключа (ковзне вікно, у пам'яті процесу)."""
import math
import threading
import time
from collections import deque

from core import ApiError


class RateLimiter:
    def __init__(self, limit, window, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._hits = {}              # key_id -> черга часових міток запитів у межах вікна
        self._lock = threading.Lock()

    def check(self, key_id):
        """Реєструє запит. Повертає скільки запитів ще лишилось, або кидає 429 з Retry-After."""
        now = self.clock()
        with self._lock:
            q = self._hits.setdefault(key_id, deque())
            while q and now - q[0] >= self.window:   # викидаємо запити, що вийшли за вікно
                q.popleft()
            if len(q) >= self.limit:
                retry = max(1, math.ceil(self.window - (now - q[0])))
                raise ApiError(429, "Перевищено ліміт запитів (%d за %d с)" % (self.limit, self.window),
                               {"Retry-After": str(retry), "X-RateLimit-Limit": str(self.limit),
                                "X-RateLimit-Remaining": "0"})
            q.append(now)
            return self.limit - len(q)
