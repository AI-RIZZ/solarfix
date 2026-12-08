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
    facts: dict = field(default_factory=dict)
    questions: list[str] = field(default_factory=list)
    rounds: int = 0
    answers: dict = field(default_factory=dict)
    weather: dict | None = None
    observations: list[str] = field(default_factory=list)
    components: list[str] = field(default_factory=list)
    priority: str = 'normal'
    demo_id: str | None = None
    report_district: str | None = None
    photo_notice: str | None = None


class CaseStore:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = RLock()
        self._cases: dict[str, Case] = {}
        self._counts: dict[str, int] = {}
        self._receipts: dict[str, tuple[int, int, dict | None]] = {}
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

    def create(self, case: Case, token: str | None = None) -> str:
        with self.lock:
            self._discard_expired()
            token = token or secrets.token_urlsafe(32)
            self._cases.setdefault(hashlib.sha256(token.encode()).hexdigest(), case)
            return token

    def claim(self, key: str) -> tuple[str, dict | None]:
        with self.lock:
            now = self.now()
            self._receipts = {key: item for key, item in self._receipts.items() if item[0] > now}
            expiry, running, result = self._receipts.get(key, (0, 0, None))
            if result is not None:
                return ('replay', result) if expiry - DAY > now else ('expired', None)
            if running > now:
                return 'busy', None
            self._receipts[key] = (now + 2 * DAY, now + 30, None)
            return 'claimed', None

    def finish(self, key: str, result: dict | None) -> None:
        with self.lock:
            expiry, _, _ = self._receipts[key]
            self._receipts[key] = (expiry, 0, result)

    def get(self, token: str) -> Case | None:
        with self.lock:
            self._discard_expired()
            return self._cases.get(hashlib.sha256(token.encode()).hexdigest())

    @contextmanager
    def edit(self, token: str):
        with self.lock:
            yield self.get(token)
