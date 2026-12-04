"""Deterministic bond cash-flow schedule generator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from bond_engine.calendar import HolidayCalendar, get_calendar
from bond_engine.errors import ScheduleGenerationError
from bond_engine.models import (
    BondSchedule,
    BondTermSheet,
    CashFlow,
    Frequency,
    StructureType,
    StubRule,
)
from bond_engine.schedule.cache import DEFAULT_SCHEDULE_CACHE, ScheduleCache
from bond_engine.schedule.day_count import add_months, is_end_of_month, year_fraction

_PREC = 50


def _generate_backward_grid(
    anchor: date,
    lower_bound: date,
    months: int,
    use_eom: bool,
) -> list[date]:
    """Generate dates backward from `anchor` down to at or below `lower_bound`."""
    dates: list[date] = [anchor]
    step = 1
    while True:
        dt = add_months(anchor, -step * months, end_of_month=use_eom)
        dates.append(dt)
        if dt <= lower_bound:
            break
        step += 1
    dates.reverse()
    return dates


def _generate_forward_grid(
    anchor: date,
    upper_bound: date,
    months: int,
    use_eom: bool,
) -> list[date]:
    """Generate dates forward from `anchor` up to at or above `upper_bound`."""
    dates: list[date] = [anchor]
    step = 1
    while True:
        dt = add_months(anchor, step * months, end_of_month=use_eom)
        dates.append(dt)
        if dt >= upper_bound:
            break
        step += 1
    return dates


def _is_regular_step(d1: date, d2: date, months: int, use_eom: bool) -> bool:
    """Return True if [d1, d2] equals a single regular coupon period."""
    return (
        add_months(d1, months, end_of_month=use_eom) == d2
        or add_months(d2, -months, end_of_month=use_eom) == d1
    )


def _build_coupon_boundaries(term_sheet: BondTermSheet) -> list[tuple[date, date, bool, bool]]:
    """Build unadjusted coupon accrual periods as (start, end, is_stub, is_first_stub)."""
    dated = term_sheet.effective_dated_date
    maturity = term_sheet.maturity_date
    freq = term_sheet.frequency

    if freq == Frequency.ZERO:
        return [(dated, maturity, False, False)]

    months = freq.months_per_period
    eom_flag = term_sheet.end_of_month
    first_cpn = term_sheet.first_coupon_date
    penult_cpn = term_sheet.penultimate_coupon_date
    stub_rule = term_sheet.stub_rule

    if first_cpn is not None and penult_cpn is not None:
        anchor_eom = eom_flag and (is_end_of_month(first_cpn) or is_end_of_month(penult_cpn))
        boundaries: list[date] = [dated]
        if first_cpn > dated and first_cpn not in boundaries:
            boundaries.append(first_cpn)
        if first_cpn < penult_cpn:
            grid = _generate_forward_grid(first_cpn, penult_cpn, months, anchor_eom)
            for dt in grid:
                if first_cpn < dt < penult_cpn:
                    boundaries.append(dt)
            if grid[-1] != penult_cpn and stub_rule == StubRule.NONE:
                raise ScheduleGenerationError("first_coupon_date and penultimate_coupon_date do not align")
        if penult_cpn not in boundaries and penult_cpn > dated:
            boundaries.append(penult_cpn)
        if maturity not in boundaries:
            boundaries.append(maturity)
    elif first_cpn is not None:
        anchor_eom = eom_flag and (is_end_of_month(maturity) or is_end_of_month(first_cpn))
        # Check if first_cpn aligns on regular grid backward from maturity
        back_from_mat = _generate_backward_grid(maturity, first_cpn, months, anchor_eom)
        if first_cpn in back_from_mat:
            boundaries = [dated] + [d for d in back_from_mat if d > dated]
        else:
            # Regular cycle anchored at first_cpn with trailing stub to maturity
            fwd = _generate_forward_grid(first_cpn, maturity, months, anchor_eom)
            boundaries = [dated] + [d for d in fwd if dated < d < maturity] + [maturity]
    elif penult_cpn is not None:
        anchor_eom = eom_flag and (is_end_of_month(penult_cpn) or is_end_of_month(dated))
        back = _generate_backward_grid(penult_cpn, dated, months, anchor_eom)
        boundaries = [dated] + [d for d in back if dated < d <= penult_cpn] + [maturity]
    elif stub_rule in (StubRule.SHORT_LAST, StubRule.LONG_LAST):
        anchor_eom = eom_flag and is_end_of_month(dated)
        fwd = _generate_forward_grid(dated, maturity, months, anchor_eom)
        if fwd[-1] == maturity:
            boundaries = fwd
        else:
            # Last element of fwd exceeds maturity; penultimate element is < maturity
            interior = fwd[:-1]
            if stub_rule == StubRule.LONG_LAST and len(interior) > 1:
                interior = interior[:-1]
            boundaries = interior + [maturity]
    else:
        anchor_eom = eom_flag and is_end_of_month(maturity)
        back = _generate_backward_grid(maturity, dated, months, anchor_eom)
        if back[0] == dated:
            boundaries = back
        else:
            if stub_rule == StubRule.NONE:
                raise ScheduleGenerationError(
                    f"Irregular period detected ({dated} to {maturity}) with stub_rule=NONE"
                )
            interior = back[1:]  # strictly > dated
            if stub_rule == StubRule.LONG_FIRST and len(interior) > 1:
                interior = interior[1:]
            boundaries = [dated] + interior

    use_eom_check = eom_flag and (
        is_end_of_month(maturity)
        or (first_cpn is not None and is_end_of_month(first_cpn))
        or (penult_cpn is not None and is_end_of_month(penult_cpn))
    )

    periods: list[tuple[date, date, bool, bool]] = []
    for idx in range(len(boundaries) - 1):
        u_start = boundaries[idx]
        u_end = boundaries[idx + 1]
        if u_end <= u_start:
            raise ScheduleGenerationError(f"Non-increasing schedule boundary: {u_start} -> {u_end}")
        is_regular = _is_regular_step(u_start, u_end, months, use_eom_check)
        is_stub = not is_regular
        is_first_stub = is_stub and idx == 0
        periods.append((u_start, u_end, is_stub, is_first_stub))
    return periods


def generate_schedule(
    term_sheet: BondTermSheet,
    *,
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> BondSchedule:
    """Generate (or retrieve from cache) the full deterministic cash-flow schedule."""
    cal = calendar if calendar is not None else get_calendar(term_sheet.calendar_id)
    cache_key = (term_sheet.cache_key_tuple(), cal.cache_key())
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    periods = _build_coupon_boundaries(term_sheet)
    freq = term_sheet.frequency
    bdc = term_sheet.business_day_convention
    day_count = term_sheet.day_count
    use_eom = term_sheet.end_of_month

    amort_map: dict[date, Decimal] = {}
    if term_sheet.structure == StructureType.AMORTIZING:
        for step in term_sheet.amortization_schedule:
            amort_map[step.payment_date] = amort_map.get(step.payment_date, Decimal("0")) + step.principal_amount
    else:
        amort_map[term_sheet.maturity_date] = term_sheet.face_value

    # If amortizing steps happen strictly inside a coupon period, split accrual sub-periods
    # so coupon interest is calculated on exact remaining principal over each sub-interval.
    timeline_periods: list[tuple[date, date, bool, bool, date, date]] = []
    if freq == Frequency.ZERO and term_sheet.structure == StructureType.AMORTIZING:
        for step in term_sheet.amortization_schedule:
            timeline_periods.append(
                (term_sheet.effective_dated_date, step.payment_date, False, False, term_sheet.effective_dated_date, step.payment_date)
            )
    else:
        amort_dates_sorted = sorted(amort_map.keys())
        for u_start, u_end, is_stub, is_first_stub in periods:
            internal = [d for d in amort_dates_sorted if u_start < d < u_end]
            if not internal:
                timeline_periods.append((u_start, u_end, is_stub, is_first_stub, u_start, u_end))
            else:
                pts = [u_start, *internal, u_end]
                for i in range(len(pts) - 1):
                    timeline_periods.append((pts[i], pts[i + 1], True, is_first_stub, u_start, u_end))

    cash_flows: list[CashFlow] = []
    accrual_meta: list[tuple[date, date, date, date, bool]] = []
    outstanding = term_sheet.face_value

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        if freq == Frequency.ZERO:
            if term_sheet.structure == StructureType.BULLET:
                u_start, u_end, _, _, ref_s, ref_e = timeline_periods[0]
                yf = year_fraction(
                    u_start,
                    u_end,
                    day_count,
                    frequency=freq,
                    ref_start=ref_s,
                    ref_end=ref_e,
                    end_of_month=use_eom,
                )
                pay_dt = cal.adjust(u_end, bdc)
                cash_flows.append(
                    CashFlow(
                        period_index=1,
                        accrual_start=u_start,
                        accrual_end=u_end,
                        payment_date=pay_dt,
                        unadjusted_start=u_start,
                        unadjusted_end=u_end,
                        year_fraction=yf,
                        period_fraction=yf,
                        outstanding_principal=outstanding,
                        coupon_amount=Decimal("0"),
                        principal_amount=term_sheet.face_value,
                        total_amount=term_sheet.face_value,
                        is_stub=False,
                    )
                )
                accrual_meta.append((u_start, u_end, ref_s, ref_e, False))
            else:
                for idx, (u_start, u_end, _, _, ref_s, ref_e) in enumerate(timeline_periods, start=1):
                    yf = year_fraction(
                        u_start,
                        u_end,
                        day_count,
                        frequency=freq,
                        ref_start=ref_s,
                        ref_end=ref_e,
                        end_of_month=use_eom,
                    )
                    prin = amort_map.get(u_end, Decimal("0"))
                    pay_dt = cal.adjust(u_end, bdc)
                    cash_flows.append(
                        CashFlow(
                            period_index=idx,
                            accrual_start=u_start,
                            accrual_end=u_end,
                            payment_date=pay_dt,
                            unadjusted_start=u_start,
                            unadjusted_end=u_end,
                            year_fraction=yf,
                            period_fraction=yf,
                            outstanding_principal=outstanding,
                            coupon_amount=Decimal("0"),
                            principal_amount=prin,
                            total_amount=prin,
                            is_stub=False,
                        )
                    )
                    accrual_meta.append((u_start, u_end, ref_s, ref_e, False))
                    outstanding -= prin
        else:
            m_dec = Decimal(freq.value)
            for idx, (seg_start, seg_end, is_stub, is_first_stub, ref_s, ref_e) in enumerate(
                timeline_periods, start=1
            ):
                yf = year_fraction(
                    seg_start,
                    seg_end,
                    day_count,
                    frequency=freq,
                    ref_start=ref_s,
                    ref_end=ref_e,
                    is_first_stub=is_first_stub,
                    end_of_month=use_eom,
                )
                if not is_stub:
                    # Regular period pays exact coupon_rate / frequency and advances 1 period.
                    period_frac = Decimal("1")
                    coupon_amt = (outstanding * term_sheet.coupon_rate) / m_dec
                else:
                    period_frac = yf * m_dec
                    coupon_amt = outstanding * term_sheet.coupon_rate * yf

                prin_amt = amort_map.get(seg_end, Decimal("0"))
                pay_dt = cal.adjust(seg_end, bdc)
                cash_flows.append(
                    CashFlow(
                        period_index=idx,
                        accrual_start=seg_start,
                        accrual_end=seg_end,
                        payment_date=pay_dt,
                        unadjusted_start=seg_start,
                        unadjusted_end=seg_end,
                        year_fraction=yf,
                        period_fraction=period_frac,
                        outstanding_principal=outstanding,
                        coupon_amount=coupon_amt,
                        principal_amount=prin_amt,
                        total_amount=coupon_amt + prin_amt,
                        is_stub=is_stub,
                    )
                )
                accrual_meta.append((seg_start, seg_end, ref_s, ref_e, is_stub))
                outstanding -= prin_amt

    schedule = BondSchedule(
        cash_flows=tuple(cash_flows),
        accrual_periods=tuple(accrual_meta),
    )
    if cache is not None:
        cache.put(cache_key, schedule)
    return schedule

