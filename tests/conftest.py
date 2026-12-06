import pytest

from app.cache import CACHE
from app.guard import METER


@pytest.fixture(autouse=True)
def fresh_counters():
    """Every test starts with an empty answer cache and zeroed limits."""
    CACHE.clear()
    with METER.lock:
        METER.reset()
    yield
