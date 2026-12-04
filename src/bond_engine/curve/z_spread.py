"""Zero-curve discounting and Z-spread solver."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from bond_engine.calendar import HolidayCalendar
from bond_engine.curve.yield_curve import YieldCurve
from bond_engine.errors import InvalidPriceError, YieldConvergenceError
from bond_engine.models import (
    BondTermSheet,
    CompoundingConvention,
    DayCountConvention,
    to_decimal,
)
from bond_engine.pricing.decimal_pricer import PreparedCashFlows, prepare_cash_flows
from bond_engine.schedule.cache import DEFAULT_SCHEDULE_CACHE, ScheduleCache
from bond_engine.schedule.day_count import year_fraction

_PREC = 50


@dataclass(frozen=True, slots=True)
class CurvePricingResult:
    """Result of discounting a bond onto a zero curve with an optional Z-spread."""

    bond_id: str
    settlement_date: date
    z_spread: Decimal
    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    pv_sum_check: Decimal
    cash_flow_times_years: tuple[Decimal, ...]
    cash_flow_pvs: tuple[Decimal, ...]


def _cash_flow_curve_times(
    prepared: PreparedCashFlows,
    curve_day_count: DayCountConvention,
) -> tuple[Decimal, ...]:
    times: list[Decimal] = []
    for cf in prepared.cash_flows:
        # Use accrual_end or payment_date? Standard curve discounting maps to payment_date!
        # Guard: if settlement_date == payment_date (rare roll edge), clamp t >= 0.
        if cf.payment_date <= prepared.settlement_date:
            times.append(Decimal("0"))
        else:
            times.append(year_fraction(prepared.settlement_date, cf.payment_date, curve_day_count))
    return tuple(times)


def _eval_curve_pv_and_deriv(
    prepared: PreparedCashFlows,
    times: tuple[Decimal, ...],
    curve: YieldCurve,
    z_spread: Decimal,
) -> tuple[Decimal, Decimal, tuple[Decimal, ...]]:
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        pvs: list[Decimal] = []
        dirty = Decimal("0")
        d_dirty_dz = Decimal("0")

        for t_k, amt in zip(times, prepared.amounts):
            if amt == Decimal("0"):
                pvs.append(Decimal("0"))
                continue
            df = curve.discount_factor(t_k, z_spread=z_spread)
            pv = amt * df
            pvs.append(pv)
            dirty += pv
            if t_k > Decimal("0"):
                if curve.compounding == CompoundingConvention.CONTINUOUS:
                    d_dirty_dz -= t_k * pv
                else:
                    r_k = curve.zero_rate(t_k)
                    d_dirty_dz -= t_k * pv / (Decimal("1") + r_k + z_spread)

        return dirty, d_dirty_dz, tuple(pvs)


def price_on_curve(
    term_sheet: BondTermSheet,
    settlement_date: date,
    curve: YieldCurve,
    *,
    z_spread: Decimal | int | str = Decimal("0"),
    curve_day_count: DayCountConvention | None = None,
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> CurvePricingResult:
    """Discount bond cash flows against a YieldCurve plus constant Z-spread."""
    z = to_decimal(z_spread, field_name="z_spread")
    dcc = curve_day_count or term_sheet.day_count
    prepared = prepare_cash_flows(term_sheet, settlement_date, calendar=calendar, cache=cache)
    times = _cash_flow_curve_times(prepared, dcc)

    dirty, _, pvs = _eval_curve_pv_and_deriv(prepared, times, curve, z)
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        pv_sum = sum(pvs, Decimal("0"))
        clean = dirty - prepared.accrued_interest

    return CurvePricingResult(
        bond_id=term_sheet.bond_id,
        settlement_date=settlement_date,
        z_spread=z,
        dirty_price=dirty,
        clean_price=clean,
        accrued_interest=prepared.accrued_interest,
        pv_sum_check=pv_sum,
        cash_flow_times_years=times,
        cash_flow_pvs=pvs,
    )


def solve_z_spread(
    term_sheet: BondTermSheet,
    settlement_date: date,
    curve: YieldCurve,
    target_price: Decimal | int | str,
    *,
    price_type: str = "clean",
    curve_day_count: DayCountConvention | None = None,
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
    tol: Decimal = Decimal("1e-16"),
    max_iter: int = 200,
) -> Decimal:
    """Solve for constant Z-spread over `curve` matching `target_price`."""
    px = to_decimal(target_price, field_name=f"target_{price_type}_price")
    dcc = curve_day_count or term_sheet.day_count
    prepared = prepare_cash_flows(term_sheet, settlement_date, calendar=calendar, cache=cache)
    times = _cash_flow_curve_times(prepared, dcc)

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        if price_type == "clean":
            target_dirty = px + prepared.accrued_interest
        elif price_type == "dirty":
            target_dirty = px
        else:
            raise InvalidPriceError(f"price_type must be 'clean' or 'dirty', got {price_type!r}")

        if target_dirty <= Decimal("0"):
            raise InvalidPriceError(f"Target dirty price must be > 0, got {target_dirty}")

        scale_tol = tol * max(Decimal("1"), target_dirty)

        # Minimum rate on curve determines annual compounding pole if ANNUAL compounding
        if curve.compounding == CompoundingConvention.ANNUAL:
            min_r = min(p.rate for p in curve.points)
            pole = -(Decimal("1") + min_r)
        else:
            pole = Decimal("-50")

        def eval_f(z: Decimal) -> tuple[Decimal, Decimal]:
            p, dp, _ = _eval_curve_pv_and_deriv(prepared, times, curve, z)
            return p - target_dirty, dp

        guess = Decimal("0")
        f_g, _ = eval_f(guess)
        if abs(f_g) <= scale_tol:
            return guess

        if f_g > Decimal("0"):
            lo = guess
            f_lo = f_g
            hi = Decimal("0.05")
            for _ in range(80):
                f_hi, _ = eval_f(hi)
                if f_hi <= Decimal("0"):
                    break
                lo = hi
                f_lo = f_hi
                hi = hi * Decimal("2") + Decimal("0.05")
            else:
                raise YieldConvergenceError("Failed to bracket upper Z-spread")
        else:
            hi = guess
            f_hi = f_g
            lo = Decimal("-0.05")
            for _ in range(80):
                if lo <= pole:
                    lo = pole + (hi - pole) * Decimal("0.5")
                if curve.compounding == CompoundingConvention.ANNUAL and lo <= pole + Decimal("1e-30"):
                    raise YieldConvergenceError("Target price exceeds annual curve compounding pole")
                f_lo, _ = eval_f(lo)
                if f_lo >= Decimal("0"):
                    break
                hi = lo
                f_hi = f_lo
                step = max(Decimal("0.05"), (guess - lo) * Decimal("2"))
                cand = lo - step
                lo = cand if cand > pole else pole + (lo - pole) * Decimal("0.25")
            else:
                raise YieldConvergenceError("Failed to bracket lower Z-spread")

        if abs(f_lo) <= scale_tol:
            return lo
        if abs(f_hi) <= scale_tol:
            return hi

        z = (lo + hi) * Decimal("0.5")
        prev_step = hi - lo
        for _ in range(max_iter):
            f_val, f_prime = eval_f(z)
            if abs(f_val) <= scale_tol:
                return z
            if f_val > Decimal("0"):
                lo = z
            else:
                hi = z
            if (hi - lo) <= tol:
                return (lo + hi) * Decimal("0.5")

            newton_ok = False
            z_next = (lo + hi) * Decimal("0.5")
            if f_prime != Decimal("0"):
                cand = z - (f_val / f_prime)
                if lo < cand < hi and abs(cand - z) < Decimal("0.9") * prev_step:
                    z_next = cand
                    prev_step = abs(cand - z)
                    newton_ok = True
            if not newton_ok:
                prev_step = (hi - lo) * Decimal("0.5")
                z_next = (lo + hi) * Decimal("0.5")
            z = z_next

        return (lo + hi) * Decimal("0.5")

