"""Holiday calendars and business-day adjustment conventions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta
from enum import Enum
from typing import Iterable

from bond_engine.errors import ValidationError


class BusinessDayConvention(str, Enum):
    """Standard fixed-income business-day roll conventions."""

    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


_WEEKEND_DAYS: frozenset[int] = frozenset({5, 6})  # Saturday=5, Sunday=6


class HolidayCalendar(ABC):
    """Abstract base class for pluggable market holiday calendars."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Canonical identifier for this calendar."""

    @abstractmethod
    def is_holiday(self, d: date) -> bool:
        """Return True if date `d` is a non-weekend market holiday."""

    @abstractmethod
    def cache_key(self) -> str:
        """Return a deterministic cache token representing calendar rules."""

    def is_weekend(self, d: date) -> bool:
        """Return True if date `d` falls on a weekend."""
        return d.weekday() in _WEEKEND_DAYS

    def is_business_day(self, d: date) -> bool:
        """Return True if date `d` is neither a weekend nor a holiday."""
        return not self.is_weekend(d) and not self.is_holiday(d)

    def adjust(self, d: date, convention: BusinessDayConvention) -> date:
        """Adjust `d` according to the given business-day convention."""
        if convention == BusinessDayConvention.UNADJUSTED:
            return d
        if self.is_business_day(d):
            return d

        if convention == BusinessDayConvention.FOLLOWING:
            cur = d + timedelta(days=1)
            while not self.is_business_day(cur):
                cur += timedelta(days=1)
            return cur

        if convention == BusinessDayConvention.PRECEDING:
            cur = d - timedelta(days=1)
            while not self.is_business_day(cur):
                cur -= timedelta(days=1)
            return cur

        if convention == BusinessDayConvention.MODIFIED_FOLLOWING:
            cur = d + timedelta(days=1)
            while not self.is_business_day(cur):
                cur += timedelta(days=1)
            if cur.month != d.month:
                cur = d - timedelta(days=1)
                while not self.is_business_day(cur):
                    cur -= timedelta(days=1)
            return cur

        raise ValidationError(f"Unsupported business-day convention: {convention}")

    def advance_business_days(self, d: date, days: int) -> date:
        """Shift date `d` by `days` business days (positive=forward, negative=backward)."""
        if days == 0:
            return d
        step = 1 if days > 0 else -1
        remaining = abs(days)
        cur = d
        while remaining > 0:
            cur += timedelta(days=step)
            if self.is_business_day(cur):
                remaining -= 1
        return cur


class WeekendCalendar(HolidayCalendar):
    """Calendar treating only Saturdays and Sundays as non-business days."""

    @property
    def name(self) -> str:
        return "WEEKEND"

    def is_holiday(self, d: date) -> bool:
        return False

    def cache_key(self) -> str:
        return "WEEKEND"


class CustomHolidayCalendar(HolidayCalendar):
    """Calendar configured from an explicit set of holiday dates."""

    def __init__(self, name: str, holidays: Iterable[date] = ()) -> None:
        if not name or not name.strip():
            raise ValidationError("Calendar name must be non-empty")
        self._name = name.strip().upper()
        self._holidays: frozenset[date] = frozenset(holidays)
        self._key = f"{self._name}:" + ",".join(d.isoformat() for d in sorted(self._holidays))

    @property
    def name(self) -> str:
        return self._name

    @property
    def holidays(self) -> frozenset[date]:
        return self._holidays

    def is_holiday(self, d: date) -> bool:
        return d in self._holidays

    def cache_key(self) -> str:
        return self._key

