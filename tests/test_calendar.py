"""Unit and edge-case tests for pluggable holiday calendars and business-day rolls."""

from __future__ import annotations

from datetime import date

import pytest

from bond_engine.calendar import (
    BusinessDayConvention,
    CustomHolidayCalendar,
    IndiaNSECalendar,
    WeekendCalendar,
    get_calendar,
    register_calendar,
)
from bond_engine.errors import ValidationError


def test_weekend_calendar_rolls() -> None:
    cal = WeekendCalendar()
    sat = date(2025, 3, 15)  # Saturday
    sun = date(2025, 3, 16)  # Sunday
    mon = date(2025, 3, 17)
    fri = date(2025, 3, 14)

    assert not cal.is_business_day(sat)
    assert not cal.is_business_day(sun)
    assert cal.is_business_day(mon)

    assert cal.adjust(sat, BusinessDayConvention.UNADJUSTED) == sat
    assert cal.adjust(sat, BusinessDayConvention.FOLLOWING) == mon
    assert cal.adjust(sun, BusinessDayConvention.FOLLOWING) == mon
    assert cal.adjust(sat, BusinessDayConvention.PRECEDING) == fri
    assert cal.adjust(sun, BusinessDayConvention.PRECEDING) == fri


def test_modified_following_crosses_month_boundary() -> None:
    cal = WeekendCalendar()
    # May 31, 2025 is Saturday -> Following is June 2 (crosses month) -> rolls back to Fri May 30
    sat_eom = date(2025, 5, 31)
    assert cal.adjust(sat_eom, BusinessDayConvention.FOLLOWING) == date(2025, 6, 2)
    assert cal.adjust(sat_eom, BusinessDayConvention.MODIFIED_FOLLOWING) == date(2025, 5, 30)


def test_india_nse_holidays_and_rolls() -> None:
    nse = IndiaNSECalendar()
    # 2025 official NSE holidays
    assert not nse.is_business_day(date(2025, 3, 14))  # Holi (Friday)
    assert not nse.is_business_day(date(2025, 8, 15))  # Independence Day (Friday)
    assert not nse.is_business_day(date(2025, 10, 21))  # Diwali Laxmi Pujan (Tuesday)
    assert not nse.is_business_day(date(2025, 10, 22))  # Diwali-Balipratipada (Wednesday)
    # Consecutive holiday roll: Oct 21-22 -> Oct 23 (Thursday)
    assert nse.adjust(date(2025, 10, 21), BusinessDayConvention.FOLLOWING) == date(2025, 10, 23)
    # 2025-03-14 (Holi, Fri) + Sat 15 + Sun 16 -> Following is Mon Mar 17
    assert nse.adjust(date(2025, 3, 14), BusinessDayConvention.FOLLOWING) == date(2025, 3, 17)

    # 2026 official NSE holidays
    assert not nse.is_business_day(date(2026, 1, 26))  # Republic Day (Monday)
    assert nse.adjust(date(2026, 1, 24), BusinessDayConvention.FOLLOWING) == date(2026, 1, 27)

    # Fixed national holiday in arbitrary future year
    assert not nse.is_business_day(date(2040, 8, 15))


def test_custom_pluggable_calendar_registry() -> None:
    custom = CustomHolidayCalendar("TEST_CAL_X", [date(2025, 7, 4)])
    register_calendar(custom)
    resolved = get_calendar("test_cal_x")
    assert resolved.adjust(date(2025, 7, 4), BusinessDayConvention.FOLLOWING) == date(2025, 7, 7)

    with pytest.raises(ValidationError):
        get_calendar("NON_EXISTENT_CALENDAR")

