"""Basit giriş denemesi sınırlayıcı.

Biri bir hesabın parolasını tahmin etmek için saniyede yüzlerce deneme
yapabilir (brute force). Aynı IP adresinden aynı kullanıcı adına kısa sürede
çok fazla HATALI giriş yapılırsa bir süre yeni denemeleri reddederiz.

Sayaçlar bellekte tutulur: sunucu yeniden başlarsa sıfırlanır ve tek sunucu
için çalışır. Küçük bir kafe için yeterli; büyük sistemlerde Redis gibi
ortak bir depo kullanılır.
"""

import time
from collections import defaultdict, deque


class LoginLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 300):
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._failures[key]
        while attempts and now - attempts[0] > self.window:
            attempts.popleft()
        return attempts

    def is_blocked(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        return len(self._prune(key, now)) >= self.max_failures

    def record_failure(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)
