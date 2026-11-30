"""Valeurs à usage unique (challenges passkey) : mémorisées jusqu'à leur expiration, puis oubliées.

En mémoire : le backend tourne avec un seul worker (cf. `backend/CLAUDE.md`). Un redémarrage vide la
liste ; un challenge émis avant reste alors rejouable jusqu'à son expiration (300 s au plus), mais il
faut aussi la signature de l'authentificateur, liée à ce challenge et à un compteur.
"""
from threading import Lock
from time import monotonic


class UsedOnce:
    def __init__(self, ttl_seconds: int):
        self.ttl_seconds = ttl_seconds
        self._seen: dict[str, float] = {}
        self._lock = Lock()

    def consume(self, value: str) -> bool:
        """Vrai la première fois ; faux si `value` a déjà servi pendant sa durée de validité."""
        now = monotonic()
        with self._lock:
            for key in [k for k, until in self._seen.items() if until <= now]:
                del self._seen[key]
            if value in self._seen:
                return False
            self._seen[value] = now + self.ttl_seconds
            return True

    def clear(self) -> None:
        with self._lock:
            self._seen.clear()
