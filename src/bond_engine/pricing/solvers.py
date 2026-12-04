"""Safeguarded Newton-Raphson + bisection yield solvers (YTM, YTC, YTP, YTW)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from bond_engine.calendar import HolidayCalendar
from bond_engine.errors import InvalidPriceError, YieldConvergenceError
from bond_engine.models import (
    BondTermSheet,
    Frequency,
    OptionPoint,
    PricingResult,
    StructureType,
    to_decimal,
)
from bond_engine.pricing.decimal_pricer import (
    PreparedCashFlows,
    discount_cash_flows,
    prepare_cash_flows,
    price_bond,
)
from bond_engine.schedule.cache import DEFAULT_SCHEDULE_CACHE, ScheduleCache
from bond_engine.schedule.day_count import year_fraction

_PREC = 50


def solve_yield_from_prepared(
    prepared: PreparedCashFlows,
    target_dirty_price: Decimal,
    *,
    initial_guess: Decimal | None = None,
    tol: Decimal = Decimal("1e-16"),
    max_iter: int = 200,
) -> Decimal:
    """Solve for yield using bracket expansion + safeguarded Newton-Raphson with bisection fallback."""
    if target_dirty_price <= Decimal("0"):
        raise InvalidPriceError(f"Target dirty price must be strictly positive, got {target_dirty_price}")

    m = 1 if prepared.frequency == Frequency.ZERO else prepared.frequency.value
    m_dec = Decimal(m)
    pole = -m_dec

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        total_cf = sum(prepared.amounts, Decimal("0"))
        if total_cf <= Decimal("0"):
            raise YieldConvergenceError("Bond has no positive remaining cash flows")

        scale_tol = tol * max(Decimal("1"), target_dirty_price)

        def eval_f(y: Decimal) -> tuple[Decimal, Decimal]:
            p, dp, _ = discount_cash_flows(prepared, y)
            return p - target_dirty_price, dp

        guess = initial_guess if initial_guess is not None else Decimal("0.05")
        if guess <= pole:
            guess = Decimal("0.05")

        f_guess, _ = eval_f(guess)
        if abs(f_guess) <= scale_tol:
            return guess

        # Establish strict bracket [lo, hi] where f(lo) >= 0 >= f(hi) (P is strictly decreasing in y).
        if f_guess > Decimal("0"):
            lo = guess
            f_lo = f_guess
            hi = max(guess + Decimal("0.05"), Decimal("0.10"))
            for _ in range(80):
                f_hi, _ = eval_f(hi)
                if f_hi <= Decimal("0"):
                    break
                lo = hi
                f_lo = f_hi
                hi = hi * Decimal("2") + Decimal("0.1")
            else:
                raise YieldConvergenceError(
                    f"Target dirty price ({target_dirty_price}) is below achievable yield range"
                )
        else:
            hi = guess
            f_hi = f_guess
            # Step lo downward toward the pole -m
            lo = guess - Decimal("0.05")
            for _ in range(80):
                if lo <= pole:
                    lo = pole + (hi - pole) * Decimal("0.5")
                if lo <= pole + Decimal("1e-30"):
                    raise YieldConvergenceError(
                        f"Target dirty price ({target_dirty_price}) exceeds valid negative-yield range"
                    )
                f_lo, _ = eval_f(lo)
                if f_lo >= Decimal("0"):
                    break
                hi = lo
                f_hi = f_lo
                # Move halfway toward the pole or step downward by doubling distance
                step_down = max(Decimal("0.05"), (guess - lo) * Decimal("2"))
                cand = lo - step_down
                lo = cand if cand > pole else pole + (lo - pole) * Decimal("0.25")
            else:
                raise YieldConvergenceError(
                    f"Failed to bracket lower yield for target dirty price ({target_dirty_price})"
                )

        if abs(f_lo) <= scale_tol:
            return lo
        if abs(f_hi) <= scale_tol:
            return hi

        # Safeguarded Newton-Raphson + Bisection hybrid
        y = (lo + hi) * Decimal("0.5")
        prev_step = hi - lo

        for _ in range(max_iter):
            f_val, f_prime = eval_f(y)
            if abs(f_val) <= scale_tol:
                return y

            if f_val > Decimal("0"):
                lo = y
                f_lo = f_val
            else:
                hi = y
                f_hi = f_val

            if (hi - lo) <= tol:
                return (lo + hi) * Decimal("0.5")

            # Candidate Newton step
            newton_ok = False
            y_next = (lo + hi) * Decimal("0.5")
            if f_prime != Decimal("0"):
                cand = y - (f_val / f_prime)
                if lo < cand < hi:
                    step = abs(cand - y)
                    # Safeguard against slow/stalling Newton steps
                    if step < Decimal("0.9") * prev_step:
                        y_next = cand
                        prev_step = step
                        newton_ok = True
            if not newton_ok:
                prev_step = (hi - lo) * Decimal("0.5")
                y_next = (lo + hi) * Decimal("0.5")

            y = y_next

        return (lo + hi) * Decimal("0.5")


def solve_ytm(
    term_sheet: BondTermSheet,
    settlement_date: date,
    target_price: Decimal | int | str,
    *,
    price_type: str = "clean",
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> Decimal:
    """Solve YTM from a clean or dirty target price."""
    px = to_decimal(target_price, field_name=f"{price_type}_price")
    prepared = prepare_cash_flows(term_sheet, settlement_date, calendar=calendar, cache=cache)
    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN
        if price_type == "clean":
            target_dirty = px + prepared.accrued_interest
        elif price_type == "dirty":
            target_dirty = px
        else:
            raise InvalidPriceError(f"price_type must be 'clean' or 'dirty', got {price_type!r}")
    return solve_yield_from_prepared(
        prepared,
        target_dirty,
        initial_guess=term_sheet.coupon_rate if term_sheet.coupon_rate > 0 else Decimal("0.05"),
    )


def _truncate_prepared_for_option(
    term_sheet: BondTermSheet,
    prepared: PreparedCashFlows,
    option_point: OptionPoint,
) -> PreparedCashFlows:
    """Construct PreparedCashFlows assuming exercise on `option_point.option_date`."""
    opt_date = option_point.option_date
    freq = term_sheet.frequency
    m_dec = Decimal(1 if freq == Frequency.ZERO else freq.value)

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        if freq == Frequency.ZERO:
            rem_principal = sum(cf.principal_amount for cf in prepared.cash_flows)
            redemption = rem_principal * option_point.price / Decimal("100")
            t_opt = year_fraction(
                prepared.settlement_date,
                opt_date,
                term_sheet.day_count,
                frequency=Frequency.ZERO,
                end_of_month=term_sheet.end_of_month,
            )
            return PreparedCashFlows(
                bond_id=prepared.bond_id,
                settlement_date=prepared.settlement_date,
                frequency=freq,
                face_value=prepared.face_value,
                accrued_interest=Decimal("0"),
                is_ex_coupon=False,
                periods=(t_opt,),
                amounts=(redemption,),
                cash_flows=(),
            )

        periods: list[Decimal] = []
        amounts: list[Decimal] = []
        for idx, (cf, p_k, amt) in enumerate(
            zip(prepared.cash_flows, prepared.periods, prepared.amounts)
        ):
            if cf.accrual_end < opt_date:
                periods.append(p_k)
                amounts.append(amt)
            elif cf.accrual_end == opt_date:
                # Exercise exactly on coupon/period end date
                cpn = Decimal("0") if (idx == 0 and prepared.is_ex_coupon) else cf.coupon_amount
                rem_prin = cf.outstanding_principal
                redemption = rem_prin * option_point.price / Decimal("100")
                periods.append(p_k)
                amounts.append(cpn + redemption)
                break
            else:
                # Option date strictly inside (max(settlement, accrual_start), accrual_end)
                full_dcf = year_fraction(
                    cf.accrual_start,
                    cf.accrual_end,
                    term_sheet.day_count,
                    frequency=freq,
                    ref_start=cf.unadjusted_start,
                    ref_end=cf.unadjusted_end,
                    is_first_stub=(cf.period_index == 1 and cf.is_stub),
                    end_of_month=term_sheet.end_of_month,
                )
                part_dcf = year_fraction(
                    cf.accrual_start,
                    opt_date,
                    term_sheet.day_count,
                    frequency=freq,
                    ref_start=cf.unadjusted_start,
                    ref_end=cf.unadjusted_end,
                    is_first_stub=(cf.period_index == 1 and cf.is_stub),
                    end_of_month=term_sheet.end_of_month,
                )
                frac_of_period = part_dcf / full_dcf if full_dcf > 0 else Decimal("0")

                if idx == 0:
                    start_ref = prepared.settlement_date
                    rem_opt_dcf = year_fraction(
                        start_ref,
                        opt_date,
                        term_sheet.day_count,
                        frequency=freq,
                        ref_start=cf.unadjusted_start,
                        ref_end=cf.unadjusted_end,
                        is_first_stub=cf.is_stub,
                        end_of_month=term_sheet.end_of_month,
                    )
                    p_opt = (rem_opt_dcf / full_dcf) * cf.period_fraction if full_dcf > 0 else Decimal("0")
                    cpn = Decimal("0") if prepared.is_ex_coupon else cf.coupon_amount * frac_of_period
                else:
                    prev_p = periods[-1]
                    p_opt = prev_p + frac_of_period * cf.period_fraction
                    cpn = cf.coupon_amount * frac_of_period

                redemption = cf.outstanding_principal * option_point.price / Decimal("100")
                periods.append(p_opt)
                amounts.append(cpn + redemption)
                break

        return PreparedCashFlows(
            bond_id=prepared.bond_id,
            settlement_date=prepared.settlement_date,
            frequency=freq,
            face_value=prepared.face_value,
            accrued_interest=prepared.accrued_interest,
            is_ex_coupon=prepared.is_ex_coupon,
            periods=tuple(periods),
            amounts=tuple(amounts),
            cash_flows=(),
        )


def compute_option_yields(
    term_sheet: BondTermSheet,
    settlement_date: date,
    *,
    dirty_price: Decimal,
    ytm: Decimal,
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> tuple[Decimal | None, date | None, Decimal | None, Decimal]:
    """Compute (ytc, worst_call_date, ytp, ytw) from dirty market price."""
    prepared = prepare_cash_flows(term_sheet, settlement_date, calendar=calendar, cache=cache)

    ytc: Decimal | None = None
    ytc_worst_date: date | None = None
    for call_pt in term_sheet.call_schedule:
        if call_pt.option_date <= settlement_date:
            continue
        opt_prep = _truncate_prepared_for_option(term_sheet, prepared, call_pt)
        y_call = solve_yield_from_prepared(opt_prep, dirty_price, initial_guess=ytm)
        if ytc is None or y_call < ytc:
            ytc = y_call
            ytc_worst_date = call_pt.option_date

    ytp: Decimal | None = None
    for put_pt in term_sheet.put_schedule:
        if put_pt.option_date <= settlement_date:
            continue
        opt_prep = _truncate_prepared_for_option(term_sheet, prepared, put_pt)
        y_put = solve_yield_from_prepared(opt_prep, dirty_price, initial_guess=ytm)
        if ytp is None or y_put > ytp:
            ytp = y_put

    ytw = ytm if ytc is None else min(ytm, ytc)
    return ytc, ytc_worst_date, ytp, ytw


def price_from_market_price(
    term_sheet: BondTermSheet,
    settlement_date: date,
    market_price: Decimal | int | str,
    *,
    price_type: str = "clean",
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> PricingResult:
    """Solve YTM from market clean/dirty price and return full PricingResult (including YTC/YTW)."""
    y = solve_ytm(
        term_sheet,
        settlement_date,
        market_price,
        price_type=price_type,
        calendar=calendar,
        cache=cache,
    )
    return price_bond(
        term_sheet,
        settlement_date,
        y,
        calendar=calendar,
        cache=cache,
        include_option_yields=True,
    )
