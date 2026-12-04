"""Day-count convention unit tests validated against published ISDA/ICMA/SIFMA examples."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

import pytest

from bond_engine.errors import DayCountError
from bond_engine.models import DayCountConvention, Frequency
from bond_engine.schedule import year_fraction


def _d(num: int, den: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        return Decimal(num) / Decimal(den)


def test_thirty_360_us_published_feb_eom_examples() -> None:
    """Validate 30/360 US (NASD/SIFMA) rules across Feb 28/29 and 31st EOM boundaries.

    Reference: SIFMA / QuantLib Thirty360::USA rules:
    - If D1 is last day of Feb -> D1=30 (and if D2 is also last day of Feb -> D2=30).
    - If D2=31 and D1 >= 30 -> D2=30; if D1=31 -> D1=30.
    """
    # Feb 28 -> Mar 31 (non-leap): D1=28->30, D2=31->30 => 30/360
    assert year_fraction(date(2007, 2, 28), date(2007, 3, 31), DayCountConvention.THIRTY_360_US) == _d(30, 360)
    # Feb 29 -> Mar 31 (leap): D1=29->30, D2=31->30 => 30/360
    assert year_fraction(date(2008, 2, 29), date(2008, 3, 31), DayCountConvention.THIRTY_360_US) == _d(30, 360)
    # Aug 31, 2007 -> Feb 29, 2008: D1=31->30, D2=29 (unchanged) => 179/360
    assert year_fraction(date(2007, 8, 31), date(2008, 2, 29), DayCountConvention.THIRTY_360_US) == _d(179, 360)
    # Feb 29, 2024 -> Feb 28, 2025: both Feb EOM => D1=30, D2=30 => 360/360 = 1
    assert year_fraction(date(2024, 2, 29), date(2025, 2, 28), DayCountConvention.THIRTY_360_US) == Decimal(1)


def test_thirty_e_360_isda_eurobond_examples() -> None:
    """Validate 30E/360 (Eurobond Basis, ISDA 2006 Section 4.16(g))."""
    # Only 31st is capped at 30; Feb 28/29 remain 28/29.
    assert year_fraction(date(2007, 2, 28), date(2007, 3, 31), DayCountConvention.THIRTY_E_360) == _d(32, 360)
    assert year_fraction(date(2008, 2, 29), date(2008, 3, 31), DayCountConvention.THIRTY_E_360) == _d(31, 360)
    assert year_fraction(date(2007, 8, 31), date(2008, 2, 29), DayCountConvention.THIRTY_E_360) == _d(179, 360)
    assert year_fraction(date(2024, 1, 31), date(2024, 3, 31), DayCountConvention.THIRTY_E_360) == _d(60, 360)


def test_act_360_and_act_365f_across_leap_year() -> None:
    """ACT/360 and ACT/365F use fixed denominators even in leap year 2024."""
    d1, d2 = date(2024, 2, 28), date(2024, 3, 1)  # 2 actual days (includes Feb 29)
    assert year_fraction(d1, d2, DayCountConvention.ACT_360) == _d(2, 360)
    assert year_fraction(d1, d2, DayCountConvention.ACT_365F) == _d(2, 365)


def test_act_act_isda_2006_examples() -> None:
    """Validate ACT/ACT ISDA (2006 ISDA Definitions Section 4.16(b))."""
    # Entire leap year 2024 -> 366/366 = 1
    assert year_fraction(date(2024, 1, 1), date(2025, 1, 1), DayCountConvention.ACT_ACT_ISDA) == Decimal(1)
    # Spanning 2023 (365) and 2024 (366): Dec 1 2023 -> Feb 1 2024 = 31/365 + 31/366
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        expected = Decimal(31) / Decimal(365) + Decimal(31) / Decimal(366)
    got = year_fraction(date(2023, 12, 1), date(2024, 2, 1), DayCountConvention.ACT_ACT_ISDA)
    assert abs(got - expected) < Decimal("1e-45")
    # Inside leap year
    assert year_fraction(date(2024, 2, 28), date(2024, 3, 1), DayCountConvention.ACT_ACT_ISDA) == _d(2, 366)


def test_act_act_icma_published_regular_short_and_long_stub() -> None:
    """Validate ACT/ACT ICMA (ISDA 2006 §4.16(c) / ICMA Rule 251).

    Published ISDA/ICMA Long Stub Example:
    - Annual bond (freq=1), regular date Feb 1, long last stub: 2023-02-01 to 2024-08-01.
    - Nominal Period 1: 2023-02-01..2024-02-01 (365 days), overlap 365 -> 365/365 = 1.
    - Nominal Period 2: 2024-02-01..2025-02-01 (366 days, leap), overlap 182 -> 182/366.
    - Total = 1 + 182/366.
    """
    # Regular semi-annual period
    reg = year_fraction(
        date(2024, 1, 15),
        date(2024, 7, 15),
        DayCountConvention.ACT_ACT_ICMA,
        frequency=Frequency.SEMI_ANNUAL,
        ref_start=date(2024, 1, 15),
        ref_end=date(2024, 7, 15),
    )
    assert reg == Decimal("0.5")

    # Published long stub example (2023-02-01 to 2024-08-01, annual)
    long_stub = year_fraction(
        date(2023, 2, 1),
        date(2024, 8, 1),
        DayCountConvention.ACT_ACT_ICMA,
        frequency=Frequency.ANNUAL,
        ref_start=date(2023, 2, 1),
        ref_end=date(2024, 8, 1),
        is_first_stub=False,
    )
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        expected = Decimal(1) + Decimal(182) / Decimal(366)
    assert abs(long_stub - expected) < Decimal("1e-45")

    # Short first stub: semi-annual Nov 1 / May 1 cycle, dated 2024-02-01, first coupon 2024-05-01
    # Notional period: 2023-11-01 to 2024-05-01 = 182 days; stub days = 90 days -> 90 / (2 * 182)
    short_first = year_fraction(
        date(2024, 2, 1),
        date(2024, 5, 1),
        DayCountConvention.ACT_ACT_ICMA,
        frequency=Frequency.SEMI_ANNUAL,
        ref_start=date(2024, 2, 1),
        ref_end=date(2024, 5, 1),
        is_first_stub=True,
    )
    assert abs(short_first - _d(90, 2 * 182)) < Decimal("1e-45")


def test_day_count_zero_and_invalid_order() -> None:
    for conv in DayCountConvention:
        assert year_fraction(date(2025, 6, 1), date(2025, 6, 1), conv) == Decimal(0)
        with pytest.raises(DayCountError):
            year_fraction(date(2025, 6, 2), date(2025, 6, 1), conv)
