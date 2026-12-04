"""Hypothesis property-based fuzz suite across randomly generated term sheets."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from bond_engine.calendar import BusinessDayConvention
from bond_engine.models import BondTermSheet, DayCountConvention, Frequency, StubRule
from bond_engine.pricing import compute_risk, price_bond, solve_ytm


@st.composite
def random_valid_bond_and_market(draw: st.DrawFn) -> tuple[BondTermSheet, date, Decimal, Decimal]:
    freq = draw(st.sampled_from(list(Frequency)))
    dcc = draw(st.sampled_from(list(DayCountConvention)))
    bdc = draw(st.sampled_from(list(BusinessDayConvention)))
    cal_id = draw(st.sampled_from(["WEEKEND", "INDIA_NSE"]))
    stub = draw(st.sampled_from([StubRule.AUTO, StubRule.SHORT_FIRST, StubRule.LONG_FIRST, StubRule.SHORT_LAST, StubRule.LONG_LAST]))

    issue_offset = draw(st.integers(min_value=0, max_value=1500))
    issue_dt = date(2023, 1, 1) + timedelta(days=issue_offset)
    tenor_days = draw(st.integers(min_value=30, max_value=3650 * 3))
    mat_dt = issue_dt + timedelta(days=tenor_days)

    face = Decimal(draw(st.sampled_from(["100", "1000", "25000", "100000"])))
    if freq == Frequency.ZERO:
        coupon = Decimal("0")
    else:
        coupon_bps = draw(st.integers(min_value=0, max_value=2000))
        coupon = Decimal(coupon_bps) / Decimal("10000")

    ex_days = draw(st.sampled_from([0, 7, 10]))
    bond = BondTermSheet(
        bond_id="FUZZ_BOND",
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue_dt,
        maturity_date=mat_dt,
        day_count=dcc,
        business_day_convention=bdc,
        calendar_id=cal_id,
        stub_rule=stub,
        ex_coupon_days=ex_days,
    )

    settle_days = draw(st.integers(min_value=0, max_value=tenor_days - 1))
    settle_dt = issue_dt + timedelta(days=settle_days)

    # Yield strictly above -m pole (e.g. -20% to +40%)
    y1_bps = draw(st.integers(min_value=-2000, max_value=4000))
    y1 = Decimal(y1_bps) / Decimal("10000")
    delta_bps = draw(st.integers(min_value=1, max_value=500))
    y2 = y1 + Decimal(delta_bps) / Decimal("10000")
    return bond, settle_dt, y1, y2


@settings(max_examples=75, deadline=None)
@given(random_valid_bond_and_market())
def test_hypothesis_all_core_invariants_hold(case: tuple[BondTermSheet, date, Decimal, Decimal]) -> None:
    """Fuzz test verifying monotonicity, round-trip, PV identity, accrued bounds, and risk parity."""
    bond, settle_dt, y1, y2 = case

    res1 = price_bond(bond, settle_dt, y1, include_option_yields=False)
    res2 = price_bond(bond, settle_dt, y2, include_option_yields=False)

    # 1. Exact Decimal PV sum identity
    assert res1.pv_sum_check == res1.dirty_price

    # 2. Strict monotonicity in yield
    assert res1.dirty_price > res2.dirty_price

    # 3. Accrued interest bounded by one period's max coupon
    max_coupon = (
        Decimal("0")
        if bond.frequency == Frequency.ZERO
        else bond.face_value * bond.coupon_rate * Decimal("2") / Decimal(bond.frequency.value)
    )
    assert abs(res1.accrued_interest) <= max_coupon + Decimal("1e-12")

    # 4. Price -> YTM -> Price round-trip <= 1e-10
    solved_y = solve_ytm(bond, settle_dt, res1.clean_price, price_type="clean")
    roundtrip = price_bond(bond, settle_dt, solved_y, include_option_yields=False)
    assert abs(roundtrip.clean_price - res1.clean_price) < Decimal("1e-10") * (bond.face_value / Decimal("100"))

    # 5. Analytical vs FD risk parity
    ana = compute_risk(bond, settle_dt, y1, method="analytical")
    fd = compute_risk(bond, settle_dt, y1, method="finite_diff", bump=Decimal("1e-6"))
    assert abs(ana.modified_duration - fd.modified_duration) < Decimal("1e-5")
    assert abs(ana.convexity - fd.convexity) < Decimal("1e-2")

