"""Pure Decimal high-precision fixed-income bond pricer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from bond_engine.calendar import HolidayCalendar
from bond_engine.errors import InvalidMarketDataError, InvalidPriceError
from bond_engine.models import (
    BondSchedule,
    BondTermSheet,
    CashFlow,
    Frequency,
    PricingResult,
    to_decimal,
)
from bond_engine.schedule.cache import DEFAULT_SCHEDULE_CACHE, ScheduleCache
from bond_engine.schedule.day_count import year_fraction
from bond_engine.schedule.generator import generate_schedule

_PREC = 50


@dataclass(frozen=True, slots=True)
class PreparedCashFlows:
    """Settlement-sliced cash flows with exact Decimal period exponents and accrued interest."""

    bond_id: str
    settlement_date: date
    frequency: Frequency
    face_value: Decimal
    accrued_interest: Decimal
    is_ex_coupon: bool
    periods: tuple[Decimal, ...]
    amounts: tuple[Decimal, ...]
    cash_flows: tuple[CashFlow, ...]


def prepare_cash_flows(
    term_sheet: BondTermSheet,
    settlement_date: date,
    *,
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> PreparedCashFlows:
    """Slice schedule as of `settlement_date`, computing accrued interest and exponents."""
    dated = term_sheet.effective_dated_date
    if settlement_date < dated:
        raise InvalidMarketDataError(
            f"settlement_date ({settlement_date}) cannot precede dated_date ({dated})"
        )
    if settlement_date >= term_sheet.maturity_date:
        raise InvalidMarketDataError(
            f"settlement_date ({settlement_date}) must precede maturity_date ({term_sheet.maturity_date})"
        )

    schedule: BondSchedule = generate_schedule(term_sheet, calendar=calendar, cache=cache)
    cfs = schedule.cash_flows
    meta = schedule.accrual_periods
    freq = term_sheet.frequency

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        if freq == Frequency.ZERO:
            periods_list: list[Decimal] = []
            amounts_list: list[Decimal] = []
            future_cfs: list[CashFlow] = []
            for cf in cfs:
                if cf.accrual_end > settlement_date:
                    t_years = year_fraction(
                        settlement_date,
                        cf.accrual_end,
                        term_sheet.day_count,
                        frequency=Frequency.ZERO,
                        end_of_month=term_sheet.end_of_month,
                    )
                    periods_list.append(t_years)
                    amounts_list.append(cf.total_amount)
                    future_cfs.append(cf)
            return PreparedCashFlows(
                bond_id=term_sheet.bond_id,
                settlement_date=settlement_date,
                frequency=freq,
                face_value=term_sheet.face_value,
                accrued_interest=Decimal("0"),
                is_ex_coupon=False,
                periods=tuple(periods_list),
                amounts=tuple(amounts_list),
                cash_flows=tuple(future_cfs),
            )

        # Find active coupon period: cf.accrual_start <= settlement_date < cf.accrual_end
        active_idx = -1
        for i, cf in enumerate(cfs):
            if cf.accrual_start <= settlement_date < cf.accrual_end:
                active_idx = i
                break
        if active_idx < 0:
            raise InvalidMarketDataError(
                f"Could not locate active coupon period for settlement_date={settlement_date}"
            )

        active_cf = cfs[active_idx]
        _, _, ref_s, ref_e, _ = meta[active_idx]
        is_first_stub = active_idx == 0 and active_cf.is_stub

        if settlement_date == active_cf.accrual_start:
            accrued_frac = Decimal("0")
            rem_frac = Decimal("1")
        else:
            full_dcf = year_fraction(
                active_cf.accrual_start,
                active_cf.accrual_end,
                term_sheet.day_count,
                frequency=freq,
                ref_start=ref_s,
                ref_end=ref_e,
                is_first_stub=is_first_stub,
                end_of_month=term_sheet.end_of_month,
            )
            accrued_dcf = year_fraction(
                active_cf.accrual_start,
                settlement_date,
                term_sheet.day_count,
                frequency=freq,
                ref_start=ref_s,
                ref_end=ref_e,
                is_first_stub=is_first_stub,
                end_of_month=term_sheet.end_of_month,
            )
            accrued_frac = Decimal("0") if full_dcf == 0 else min(Decimal("1"), accrued_dcf / full_dcf)
            rem_frac = Decimal("1") - accrued_frac

        is_ex_coupon = False
        if term_sheet.ex_coupon_days > 0:
            ex_date = active_cf.accrual_end - timedelta(days=term_sheet.ex_coupon_days)
            if settlement_date >= ex_date:
                is_ex_coupon = True

        if is_ex_coupon:
            accrued_interest = -(active_cf.coupon_amount * rem_frac)
        else:
            accrued_interest = active_cf.coupon_amount * accrued_frac

        periods_list = []
        amounts_list = []
        future_cfs = []
        cum_p = rem_frac * active_cf.period_fraction

        for offset, cf in enumerate(cfs[active_idx:]):
            if offset > 0:
                cum_p = cum_p + cf.period_fraction
            amt = cf.principal_amount if (offset == 0 and is_ex_coupon) else cf.total_amount
            periods_list.append(cum_p)
            amounts_list.append(amt)
            future_cfs.append(cf)

        return PreparedCashFlows(
            bond_id=term_sheet.bond_id,
            settlement_date=settlement_date,
            frequency=freq,
            face_value=term_sheet.face_value,
            accrued_interest=accrued_interest,
            is_ex_coupon=is_ex_coupon,
            periods=tuple(periods_list),
            amounts=tuple(amounts_list),
            cash_flows=tuple(future_cfs),
        )


def discount_cash_flows(
    prepared: PreparedCashFlows,
    ytm: Decimal,
) -> tuple[Decimal, Decimal, tuple[Decimal, ...]]:
    """Evaluate exact Decimal dirty price, dP/dy, and individual discounted cash flows."""
    m = 1 if prepared.frequency == Frequency.ZERO else prepared.frequency.value
    m_dec = Decimal(m)

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        base = Decimal("1") + (ytm / m_dec)
        if base <= Decimal("0"):
            raise InvalidMarketDataError(
                f"Yield ({ytm}) violates compounding pole 1 + y/m > 0 (m={m})"
            )

        inv_base = Decimal("1") / base
        one = Decimal("1")
        pvs: list[Decimal] = []
        dirty = Decimal("0")
        d_dirty_dy = Decimal("0")
        prev_p: Decimal | None = None
        prev_df: Decimal | None = None

        for p_k, amt in zip(prepared.periods, prepared.amounts):
            if prev_p is not None and prev_df is not None and (p_k - prev_p) == one:
                df = prev_df * inv_base
            else:
                df = base ** (-p_k)
            prev_p = p_k
            prev_df = df

            if amt == 0:
                pvs.append(Decimal("0"))
                continue
            pv = amt * df
            pvs.append(pv)
            dirty += pv
            d_dirty_dy -= (p_k / m_dec) * pv * inv_base

        return dirty, d_dirty_dy, tuple(pvs)


def price_from_prepared(
    prepared: PreparedCashFlows,
    ytm: Decimal | int | str,
) -> tuple[Decimal, Decimal, Decimal]:
    """Compute (dirty_price, clean_price, pv_sum) from PreparedCashFlows."""
    y = to_decimal(ytm, field_name="ytm")
    dirty, _, pvs = discount_cash_flows(prepared, y)
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        pv_sum = sum(pvs, Decimal("0"))
        clean = dirty - prepared.accrued_interest
        return dirty, clean, pv_sum


def price_bond(
    term_sheet: BondTermSheet,
    settlement_date: date,
    ytm: Decimal | int | str,
    *,
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
    include_option_yields: bool = True,
) -> PricingResult:
    """Price a bond at a given YTM using pure Decimal arithmetic."""
    from bond_engine.pricing.solvers import compute_option_yields

    y = to_decimal(ytm, field_name="ytm")
    prepared = prepare_cash_flows(term_sheet, settlement_date, calendar=calendar, cache=cache)
    dirty, clean, pv_sum = price_from_prepared(prepared, y)

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        scale = Decimal("100") / term_sheet.face_value
        clean_pct = clean * scale
        dirty_pct = dirty * scale
        accrued_pct = prepared.accrued_interest * scale

    ytc = ytc_date = ytp = ytw = None
    if include_option_yields and (term_sheet.call_schedule or term_sheet.put_schedule):
        ytc, ytc_date, ytp, ytw = compute_option_yields(
            term_sheet,
            settlement_date,
            dirty_price=dirty,
            ytm=y,
            calendar=calendar,
            cache=cache,
        )

    return PricingResult(
        bond_id=term_sheet.bond_id,
        settlement_date=settlement_date,
        ytm=y,
        clean_price=clean,
        dirty_price=dirty,
        accrued_interest=prepared.accrued_interest,
        clean_price_pct=clean_pct,
        dirty_price_pct=dirty_pct,
        accrued_interest_pct=accrued_pct,
        is_ex_coupon=prepared.is_ex_coupon,
        pv_sum_check=pv_sum,
        cash_flows=prepared.cash_flows,
        ytc=ytc,
        ytc_worst_date=ytc_date,
        ytp=ytp,
        ytw=ytw,
    )


def validate_target_price(price: Decimal | int | str, *, price_type: str = "clean") -> Decimal:
    """Validate target clean/dirty price and return Decimal."""
    px = to_decimal(price, field_name=f"target_{price_type}_price")
    if px <= Decimal("0") and price_type == "dirty":
        raise InvalidPriceError(f"Target dirty price must be > 0, got {px}")
    return px
