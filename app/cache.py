"""Remembers answers to first questions, so the same lesson question is not sent to the model again.

Only a question with no earlier conversation is cached, because a follow-up depends on what came before.
Kept in memory: it empties when the service restarts, which is also when new lessons go live.
Set CACHE_TTL_SECONDS=0 to turn it off.
"""
import copy
import threading
import time
from collections import OrderedDict

from app.config import setting
from app.guard import METER

MAX_ENTRIES = 2000


class AnswerCache:
    def __init__(self):
        self.lock = threading.Lock()
        self.items: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()

    @staticmethod
    def ttl() -> int:
        try:
            return max(0, int(setting("CACHE_TTL_SECONDS", "86400")))
        except ValueError:
            return 0

    @staticmethod
    def key(message: str, lesson_id: str | None) -> tuple:
        return (" ".join(message.lower().split()), lesson_id)

    def get(self, key: tuple) -> dict | None:
        if not self.ttl():
            return None
        with self.lock:
            entry = self.items.get(key)
            if entry and time.monotonic() - entry[0] <= self.ttl():
                self.items.move_to_end(key)
                METER.count("cache_hits")
                return copy.deepcopy(entry[1])
            self.items.pop(key, None)
        METER.count("cache_misses")
        return None

    def put(self, key: tuple, value: dict):
        if not self.ttl():
            return
        with self.lock:
            self.items[key] = (time.monotonic(), copy.deepcopy(value))
            self.items.move_to_end(key)
            while len(self.items) > MAX_ENTRIES:
                self.items.popitem(last=False)

    def clear(self):
        with self.lock:
            self.items.clear()


CACHE = AnswerCache()
