"""Analytical and finite-difference bond risk metrics (duration, convexity, DV01)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from bond_engine.calendar import HolidayCalendar
from bond_engine.errors import ValidationError
from bond_engine.models import BondTermSheet, Frequency, RiskMetrics, to_decimal
from bond_engine.pricing.decimal_pricer import (
    PreparedCashFlows,
    discount_cash_flows,
    prepare_cash_flows,
)
from bond_engine.schedule.cache import DEFAULT_SCHEDULE_CACHE, ScheduleCache

_PREC = 50


def compute_risk_from_prepared(
    prepared: PreparedCashFlows,
    ytm: Decimal | int | str,
    *,
    method: str = "analytical",
    bump: Decimal = Decimal("1e-6"),
) -> RiskMetrics:
    """Compute Macaulay duration, modified duration, convexity, and DV01."""
    y = to_decimal(ytm, field_name="ytm")
    m = 1 if prepared.frequency == Frequency.ZERO else prepared.frequency.value
    m_dec = Decimal(m)

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        dirty, _, pvs = discount_cash_flows(prepared, y)
        if dirty <= Decimal("0"):
            raise ValidationError("Dirty price must be > 0 for risk calculation")

        if method == "analytical":
            one_plus = Decimal("1") + y / m_dec
            mac_num = Decimal("0")
            conv_num = Decimal("0")
            for p_k, pv_k in zip(prepared.periods, pvs):
                t_k = p_k / m_dec
                mac_num += t_k * pv_k
                conv_num += t_k * (t_k + Decimal("1") / m_dec) * pv_k

            d_mac = mac_num / dirty
            d_mod = d_mac / one_plus
            convexity = conv_num / (dirty * one_plus * one_plus)
            dv01 = d_mod * dirty * Decimal("0.0001")
            return RiskMetrics(
                macaulay_duration=d_mac,
                modified_duration=d_mod,
                convexity=convexity,
                dv01=dv01,
                method="analytical",
            )

        if method == "finite_diff":
            h = to_decimal(bump, field_name="bump")
            if h <= Decimal("0"):
                raise ValidationError("Finite-difference bump h must be > 0")
            # Ensure y - h stays strictly above the compounding pole -m
            pole_dist = Decimal("1") + (y / m_dec)
            max_safe_h = (pole_dist * m_dec) * Decimal("0.25")
            if h >= max_safe_h:
                h = max_safe_h

            p_up, _, _ = discount_cash_flows(prepared, y + h)
            p_dn, _, _ = discount_cash_flows(prepared, y - h)
            d_mod = -(p_up - p_dn) / (Decimal("2") * h * dirty)
            d_mac = d_mod * (Decimal("1") + y / m_dec)
            convexity = (p_up - Decimal("2") * dirty + p_dn) / (h * h * dirty)
            dv01 = d_mod * dirty * Decimal("0.0001")
            return RiskMetrics(
                macaulay_duration=d_mac,
                modified_duration=d_mod,
                convexity=convexity,
                dv01=dv01,
                method="finite_diff",
            )

        raise ValidationError(f"Unsupported risk method: {method!r}")


def compute_risk(
    term_sheet: BondTermSheet,
    settlement_date: date,
    ytm: Decimal | int | str,
    *,
    method: str = "analytical",
    bump: Decimal = Decimal("1e-6"),
    calendar: HolidayCalendar | None = None,
    cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> RiskMetrics:
    """Compute bond risk metrics analytically or via central finite difference."""
    prepared = prepare_cash_flows(term_sheet, settlement_date, calendar=calendar, cache=cache)
    return compute_risk_from_prepared(prepared, ytm, method=method, bump=bump)

