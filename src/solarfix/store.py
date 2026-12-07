import hashlib
import hmac
import secrets
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import RLock

DAY = 24 * 60 * 60


class CaseConflict(Exception):
    pass


@dataclass
class Case:
    scenario: str
    outcome: str
    reason: str
    concerns: list[str]
    appliances: list[dict]
    expires_at: int
    turns: deque = field(default_factory=lambda: deque(maxlen=6))
    request_ids: deque = field(default_factory=lambda: deque(maxlen=64))


class CaseStore:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = RLock()
        self._cases: dict[str, Case] = {}
        self._counts: dict[str, int] = {}
        self._day = -1
        self._counter_key = secrets.token_bytes(32)

    def now(self) -> int:
        return int(self.clock())

    def _discard_expired(self):
        self._cases = {key: case for key, case in self._cases.items() if case.expires_at > self.now()}

    def allow_diagnosis(self, nonce: str) -> bool:
        with self.lock:
            day = self.now() // DAY
            if day != self._day:
                self._counts.clear()
                self._day = day
            key = hmac.new(self._counter_key, f"{day}:{nonce}".encode(), "sha256").hexdigest()
            count = self._counts.get(key, 0)
            if count >= 10:
                return False
            self._counts[key] = count + 1
            return True

    def create(self, case: Case) -> str:
        with self.lock:
            self._discard_expired()
            token = secrets.token_urlsafe(32)
            self._cases[hashlib.sha256(token.encode()).hexdigest()] = case
            return token

    def get(self, token: str) -> Case | None:
        with self.lock:
            self._discard_expired()
            return self._cases.get(hashlib.sha256(token.encode()).hexdigest())

    @contextmanager
    def edit(self, token: str):
        with self.lock:
            yield self.get(token)
