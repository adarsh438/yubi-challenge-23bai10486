"""India NSE fixed-income and equity market holiday calendar."""

from __future__ import annotations

from datetime import date
from typing import Iterable

from bond_engine.calendar.base import HolidayCalendar

# Fixed-date Indian national / state exchange holidays (month, day).
_FIXED_ANNUAL_HOLIDAYS: tuple[tuple[int, int], ...] = (
    (1, 26),   # Republic Day
    (5, 1),    # Maharashtra Day
    (8, 15),   # Independence Day
    (10, 2),   # Mahatma Gandhi Jayanti
    (12, 25),  # Christmas
)

# Official NSE trading holidays for 2024-2026 (including lunar/movable holidays)
# plus major fixed-date and known 2027 Indian market holidays.
_NSE_EXCHANGE_HOLIDAYS: frozenset[date] = frozenset(
    {
        # 2024 NSE holidays
        date(2024, 1, 22),   # Special Holiday (Ram Mandir)
        date(2024, 1, 26),   # Republic Day
        date(2024, 3, 8),    # Mahashivratri
        date(2024, 3, 25),   # Holi
        date(2024, 3, 29),   # Good Friday
        date(2024, 4, 11),   # Id-Ul-Fitr
        date(2024, 4, 17),   # Ram Navami
        date(2024, 5, 1),    # Maharashtra Day
        date(2024, 5, 20),   # General Elections (Mumbai)
        date(2024, 6, 17),   # Bakri Id
        date(2024, 7, 17),   # Muharram
        date(2024, 8, 15),   # Independence Day
        date(2024, 10, 2),   # Gandhi Jayanti
        date(2024, 11, 1),   # Diwali Laxmi Pujan
        date(2024, 11, 15),  # Guru Nanak Jayanti
        date(2024, 12, 25),  # Christmas
        # 2025 NSE trading holidays (official NSE circular)
        date(2025, 2, 26),   # Mahashivratri
        date(2025, 3, 14),   # Holi
        date(2025, 3, 31),   # Id-Ul-Fitr (Ramadan Eid)
        date(2025, 4, 10),   # Shri Mahavir Jayanti
        date(2025, 4, 14),   # Dr. Baba Saheb Ambedkar Jayanti
        date(2025, 4, 18),   # Good Friday
        date(2025, 5, 1),    # Maharashtra Day
        date(2025, 8, 15),   # Independence Day
        date(2025, 8, 27),   # Ganesh Chaturthi
        date(2025, 10, 2),   # Mahatma Gandhi Jayanti / Dussehra
        date(2025, 10, 21),  # Diwali Laxmi Pujan
        date(2025, 10, 22),  # Diwali-Balipratipada
        date(2025, 11, 5),   # Prakash Gurpurb Sri Guru Nanak Dev
        date(2025, 12, 25),  # Christmas
        # 2026 NSE trading holidays (official NSE circular)
        date(2026, 1, 26),   # Republic Day
        date(2026, 3, 3),    # Holi
        date(2026, 3, 26),   # Shri Ram Navami
        date(2026, 3, 31),   # Shri Mahavir Jayanti
        date(2026, 4, 3),    # Good Friday
        date(2026, 4, 14),   # Dr. Baba Saheb Ambedkar Jayanti
        date(2026, 5, 1),    # Maharashtra Day
        date(2026, 5, 28),   # Bakri Id
        date(2026, 6, 26),   # Muharram
        date(2026, 9, 14),   # Ganesh Chaturthi
        date(2026, 10, 2),   # Mahatma Gandhi Jayanti
        date(2026, 10, 20),  # Dussehra
        date(2026, 11, 10),  # Diwali-Balipratipada
        date(2026, 11, 24),  # Prakash Gurpurb Sri Guru Nanak Dev
        date(2026, 12, 25),  # Christmas
        # 2027 fixed & major movable holidays
        date(2027, 1, 26),   # Republic Day
        date(2027, 3, 22),   # Holi
        date(2027, 3, 26),   # Good Friday
        date(2027, 4, 14),   # Ambedkar Jayanti
        date(2027, 5, 1),    # Maharashtra Day
        date(2027, 8, 15),   # Independence Day
        date(2027, 10, 2),   # Gandhi Jayanti
        date(2027, 12, 25),  # Christmas
    }
)


class IndiaNSECalendar(HolidayCalendar):
    """National Stock Exchange of India (NSE) holiday calendar.

    Combines official 2024-2027 NSE holiday tables with fixed national/state
    holidays (Jan 26, May 1, Aug 15, Oct 2, Dec 25) for arbitrary years, and
    supports custom holiday additions/exclusions.
    """

    def __init__(
        self,
        extra_holidays: Iterable[date] = (),
        removed_holidays: Iterable[date] = (),
    ) -> None:
        self._extra = frozenset(extra_holidays)
        self._removed = frozenset(removed_holidays)
        self._holidays = (_NSE_EXCHANGE_HOLIDAYS | self._extra) - self._removed
        extra_str = ",".join(d.isoformat() for d in sorted(self._extra))
        rem_str = ",".join(d.isoformat() for d in sorted(self._removed))
        self._key = f"INDIA_NSE|+{extra_str}|-{rem_str}"

    @property
    def name(self) -> str:
        return "INDIA_NSE"

    def is_holiday(self, d: date) -> bool:
        if d in self._removed:
            return False
        if d in self._holidays:
            return True
        return (d.month, d.day) in _FIXED_ANNUAL_HOLIDAYS

    def cache_key(self) -> str:
        return self._key

