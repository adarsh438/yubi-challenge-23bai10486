"""Deterministic LRU schedule cache keyed by normalized term-sheet and calendar."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock

from bond_engine.models import BondSchedule


@dataclass(frozen=True, slots=True)
class CacheStats:
    hits: int
    misses: int
    size: int
    maxsize: int


class ScheduleCache:
    """Thread-safe deterministic LRU cache for compiled bond schedules."""

    def __init__(self, maxsize: int = 16384) -> None:
        if maxsize <= 0:
            raise ValueError("maxsize must be > 0")
        self._maxsize = maxsize
        self._store: OrderedDict[tuple[object, ...], BondSchedule] = OrderedDict()
        self._lock = RLock()
        self._hits = 0
        self._misses = 0

    def get(self, key: tuple[object, ...]) -> BondSchedule | None:
        with self._lock:
            val = self._store.get(key)
            if val is None:
                self._misses += 1
                return None
            self._hits += 1
            self._store.move_to_end(key)
            return val

    def put(self, key: tuple[object, ...], schedule: BondSchedule) -> None:
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
                self._store[key] = schedule
                return
            self._store[key] = schedule
            if len(self._store) > self._maxsize:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._hits = 0
            self._misses = 0

    def stats(self) -> CacheStats:
        with self._lock:
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                size=len(self._store),
                maxsize=self._maxsize,
            )


DEFAULT_SCHEDULE_CACHE = ScheduleCache(maxsize=16384)

