"""Day-count fraction calculations in exact Decimal arithmetic.

Implements:
- 30/360 US (NASD / SIFMA / US Bond Basis with Feb EOM rule)
- 30E/360 (Eurobond Basis / ISDA 2006 Section 4.16(g))
- ACT/360
- ACT/365F (Actual/365 Fixed)
- ACT/ACT ISDA (ISDA 2006 Section 4.16(b))
- ACT/ACT ICMA (ISDA 2006 Section 4.16(c) / ICMA Rule 251, including short/long stubs)
"""

from __future__ import annotations

import calendar as std_calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from bond_engine.errors import DayCountError
from bond_engine.models import DayCountConvention, Frequency

_PREC = 50


def is_end_of_month(d: date) -> bool:
    """Return True if `d` is the last calendar day of its month."""
    return d.day == std_calendar.monthrange(d.year, d.month)[1]


def add_months(d: date, months: int, *, end_of_month: bool = True) -> date:
    """Add `months` (positive or negative) to date `d`, optionally preserving EOM."""
    total_months = (d.year * 12 + (d.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    if year < 1 or year > 9999:
        raise DayCountError(f"Date year out of range after adding {months} months: {year}")
    last_day = std_calendar.monthrange(year, month)[1]
    if end_of_month and is_end_of_month(d):
        day = last_day
    else:
        day = min(d.day, last_day)
    return date(year, month, day)


def _is_feb_eom(d: date) -> bool:
    return d.month == 2 and d.day == std_calendar.monthrange(d.year, 2)[1]


def _thirty_360_us(start: date, end: date) -> Decimal:
    d1, m1, y1 = start.day, start.month, start.year
    d2, m2, y2 = end.day, end.month, end.year

    if d1 == 31:
        d1 = 30
    if _is_feb_eom(start):
        if _is_feb_eom(end):
            d2 = 30
        d1 = 30
    if d2 == 31 and d1 >= 30:
        d2 = 30

    days = 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        return Decimal(days) / Decimal(360)


def _thirty_e_360(start: date, end: date) -> Decimal:
    d1, m1, y1 = start.day, start.month, start.year
    d2, m2, y2 = end.day, end.month, end.year

    if d1 == 31:
        d1 = 30
    if d2 == 31:
        d2 = 30

    days = 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        return Decimal(days) / Decimal(360)


def _act_360(start: date, end: date) -> Decimal:
    days = (end - start).days
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        return Decimal(days) / Decimal(360)


def _act_365f(start: date, end: date) -> Decimal:
    days = (end - start).days
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        return Decimal(days) / Decimal(365)


def _act_act_isda(start: date, end: date) -> Decimal:
    if start == end:
        return Decimal("0")
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        total = Decimal("0")
        for year in range(start.year, end.year + 1):
            y_start = start if year == start.year else date(year, 1, 1)
            y_end = end if year == end.year else date(year + 1, 1, 1)
            if y_end > y_start:
                denom = 366 if std_calendar.isleap(year) else 365
                total += Decimal((y_end - y_start).days) / Decimal(denom)
        return total


def _icma_notional_periods_backward(anchor_end: date, target_start: date, months: int, eom: bool) -> list[tuple[date, date]]:
    periods: list[tuple[date, date]] = []
    cur_end = anchor_end
    while cur_end > target_start:
        cur_start = add_months(cur_end, -months, end_of_month=eom)
        periods.append((cur_start, cur_end))
        cur_end = cur_start
    periods.reverse()
    return periods


def _icma_notional_periods_forward(anchor_start: date, target_end: date, months: int, eom: bool) -> list[tuple[date, date]]:
    periods: list[tuple[date, date]] = []
    cur_start = anchor_start
    while cur_start < target_end:
        cur_end = add_months(cur_start, months, end_of_month=eom)
        periods.append((cur_start, cur_end))
        cur_start = cur_end
    return periods


def _act_act_icma(
    start: date,
    end: date,
    *,
    frequency: Frequency,
    ref_start: date | None = None,
    ref_end: date | None = None,
    is_first_stub: bool = False,
    end_of_month: bool = True,
) -> Decimal:
    if start == end:
        return Decimal("0")

    m = 1 if frequency == Frequency.ZERO else frequency.value
    months = 12 // m

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        # Fast exact single regular reference period check
        if ref_start is not None and ref_end is not None:
            if ref_end <= ref_start:
                raise DayCountError("ICMA ref_end must be strictly after ref_start")
            is_regular_ref = (
                add_months(ref_start, months, end_of_month=end_of_month) == ref_end
                or add_months(ref_end, -months, end_of_month=end_of_month) == ref_start
            )
            if is_regular_ref and ref_start <= start and end <= ref_end:
                denom = Decimal(m) * Decimal((ref_end - ref_start).days)
                return Decimal((end - start).days) / denom

            # Reference period itself is a stub or [start, end] spans multiple periods
            if is_first_stub:
                notional = _icma_notional_periods_backward(ref_end, start, months, end_of_month)
            else:
                notional = _icma_notional_periods_forward(ref_start, end, months, end_of_month)
        else:
            # No reference bounds provided (e.g. arbitrary curve/zero-coupon interval):
            # build regular notional periods forward from `start`.
            notional = _icma_notional_periods_forward(start, end, months, end_of_month)

        total = Decimal("0")
        for n_start, n_end in notional:
            overlap_start = max(start, n_start)
            overlap_end = min(end, n_end)
            if overlap_end > overlap_start:
                overlap_days = (overlap_end - overlap_start).days
                period_days = (n_end - n_start).days
                total += Decimal(overlap_days) / (Decimal(m) * Decimal(period_days))
        return total


def year_fraction(
    start: date,
    end: date,
    convention: DayCountConvention,
    *,
    frequency: Frequency = Frequency.SEMI_ANNUAL,
    ref_start: date | None = None,
    ref_end: date | None = None,
    is_first_stub: bool = False,
    end_of_month: bool = True,
) -> Decimal:
    """Compute exact Decimal day-count fraction between `start` and `end`."""
    if end < start:
        raise DayCountError(f"end ({end}) cannot precede start ({start})")
    if start == end:
        return Decimal("0")

    if convention == DayCountConvention.THIRTY_360_US:
        return _thirty_360_us(start, end)
    if convention == DayCountConvention.THIRTY_E_360:
        return _thirty_e_360(start, end)
    if convention == DayCountConvention.ACT_360:
        return _act_360(start, end)
    if convention == DayCountConvention.ACT_365F:
        return _act_365f(start, end)
    if convention == DayCountConvention.ACT_ACT_ISDA:
        return _act_act_isda(start, end)
    if convention == DayCountConvention.ACT_ACT_ICMA:
        return _act_act_icma(
            start,
            end,
            frequency=frequency,
            ref_start=ref_start,
            ref_end=ref_end,
            is_first_stub=is_first_stub,
            end_of_month=end_of_month,
        )

    raise DayCountError(f"Unsupported day-count convention: {convention}")
