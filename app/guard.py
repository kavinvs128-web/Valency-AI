"""Protects the model quota and the bill when many students use the tutor at once.

Every model call goes through here (see app/llm/__init__.py):
  1. A limit on calls per minute and per day, for all students together. Over the limit, the caller gets `Busy`
     and the website tells the student to try again shortly, instead of Gemini returning errors for everyone.
  2. A second model is tried once if the main one is overloaded.
  3. Counts and timings are kept for /metrics. Question text is never logged.

Counters live in this process. If you run several worker processes, each has its own limit.
"""
import logging
import threading
import time
from collections import deque

from app.config import setting
from app.llm.providers import LLMError

log = logging.getLogger("valency.ai")


class Busy(LLMError):
    """Our own limit was reached (not a Gemini error). The caller should ask the student to try again soon."""

    def __init__(self, retry_after: int):
        super().__init__("The AI is busy", 429)
        self.retry_after = retry_after


def _number(name: str, default: int) -> int:
    try:
        return max(0, int(setting(name, str(default))))
    except ValueError:
        return default


class Meter:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.recent = deque()  # times of calls in the last minute
        self.day, self.today = time.strftime("%Y-%m-%d"), 0
        self.counts = {"calls": 0, "errors": 0, "busy": 0, "fallbacks": 0, "cache_hits": 0, "cache_misses": 0}
        self.total_ms = 0.0

    def admit(self):
        """Raises Busy when this call would pass the per-minute or per-day limit (0 means no limit)."""
        per_minute, per_day = _number("MAX_CALLS_PER_MINUTE", 0), _number("MAX_CALLS_PER_DAY", 0)
        now = time.monotonic()
        with self.lock:
            while self.recent and now - self.recent[0] > 60:
                self.recent.popleft()
            if time.strftime("%Y-%m-%d") != self.day:
                self.day, self.today = time.strftime("%Y-%m-%d"), 0
            if per_day and self.today >= per_day:
                self.counts["busy"] += 1
                raise Busy(retry_after=3600)
            if per_minute and len(self.recent) >= per_minute:
                self.counts["busy"] += 1
                raise Busy(retry_after=max(1, int(60 - (now - self.recent[0])) + 1))
            self.recent.append(now)
            self.today += 1

    def count(self, name: str, amount: int = 1):
        with self.lock:
            self.counts[name] += amount

    def finish(self, milliseconds: float, ok: bool):
        with self.lock:
            self.counts["calls"] += 1
            self.counts["errors"] += 0 if ok else 1
            self.total_ms += milliseconds

    def snapshot(self) -> dict:
        with self.lock:
            calls = self.counts["calls"]
            return {**self.counts, "calls_today": self.today, "calls_last_minute": len(self.recent),
                    "average_ms": round(self.total_ms / calls) if calls else 0}


METER = Meter()


def retryable(error: LLMError) -> bool:
    return error.status in {429, 500, 503} or "Timeout" in str(error)


class GuardedLLM:
    def __init__(self, main, fallback=None, meter: Meter = METER):
        # Backups are tried in order: a spare model of the same provider, then another provider.
        self.fallbacks = [fallback] if fallback and not isinstance(fallback, (list, tuple)) else list(fallback or [])
        self.fallback = self.fallbacks[0] if self.fallbacks else None
        self.main, self.meter = main, meter

    def generate(self, system: str, user: str, schema: dict | None = None) -> str:
        self.meter.admit()
        started = time.monotonic()
        try:
            answer = self._generate(system, user, schema)
        except LLMError as error:
            self.meter.finish((time.monotonic() - started) * 1000, ok=False)
            log.error("model call failed: %s", error)
            raise
        self.meter.finish((time.monotonic() - started) * 1000, ok=True)
        return answer

    def _generate(self, system: str, user: str, schema: dict | None) -> str:
        models = [self.main, *self.fallbacks]
        for number, model in enumerate(models, 1):
            try:
                return model.generate(system, user, schema)
            except LLMError as failed:
                if number == len(models) or not retryable(failed):
                    raise
                self.meter.count("fallbacks")
                log.warning("model call failed (%s), trying the next model", failed)


class GuardedEmbedder:
    """Only a student's question counts against the limit. Indexing the lessons is run by you, not by students."""

    def __init__(self, inner, meter: Meter = METER):
        self.inner, self.meter = inner, meter
        self.name = inner.name

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        if query:
            self.meter.admit()
        return self.inner.embed(texts, query)
