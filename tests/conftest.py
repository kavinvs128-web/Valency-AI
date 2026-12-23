import pytest

from app.cache import CACHE
from app.guard import METER


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch):
    """Every test starts with an empty answer cache and zeroed limits, whatever the real .env says."""
    for name in ("MAX_CALLS_PER_MINUTE", "MAX_CALLS_PER_DAY", "LLM_FALLBACK_PROVIDER", "AI_SERVICE_KEY", "LLM_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    CACHE.clear()
    with METER.lock:
        METER.reset()
    yield
