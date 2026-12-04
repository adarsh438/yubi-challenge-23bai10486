"""Non-negotiable pricing invariants and edge-case tests."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

import pytest

from bond_engine.calendar import BusinessDayConvention
from bond_engine.errors import InvalidMarketDataError, InvalidPriceError, YieldConvergenceError
from bond_engine.models import (
    BondTermSheet,
    DayCountConvention,
    Frequency,
    OptionPoint,
    StructureType,
    StubRule,
    make_level_amortizing_schedule,
)
from bond_engine.pricing import (
    discount_cash_flows,
    prepare_cash_flows,
    price_bond,
    price_from_market_price,
    solve_ytm,
)
from bond_engine.schedule import year_fraction


@pytest.mark.parametrize("freq", [Frequency.ANNUAL, Frequency.SEMI_ANNUAL, Frequency.QUARTERLY, Frequency.MONTHLY])
@pytest.mark.parametrize("dcc", list(DayCountConvention))
def test_par_bond_invariant(freq: Frequency, dcc: DayCountConvention) -> None:
    """Par bond: coupon == YTM implies clean price == 100 on coupon dates."""
    coupon = Decimal("0.075")
    bond = BondTermSheet(
        bond_id=f"PAR_{freq.name}_{dcc.name}",
        face_value=Decimal("1000"),
        coupon_rate=coupon,
        frequency=freq,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        day_count=dcc,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    for settle in (date(2024, 1, 15), date(2025, 1, 15), date(2026, 1, 15)):
        res = price_bond(bond, settle, coupon)
        assert res.accrued_interest == Decimal("0")
        assert abs(res.clean_price_pct - Decimal("100")) < Decimal("1e-35")


@pytest.mark.parametrize("dcc", list(DayCountConvention))
def test_zero_coupon_formula_invariant(dcc: DayCountConvention) -> None:
    """Zero-coupon price equals face / (1 + y)^t under the chosen day-count convention."""
    bond = BondTermSheet(
        bond_id=f"ZERO_{dcc.name}",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        frequency=Frequency.ZERO,
        issue_date=date(2024, 2, 29),
        maturity_date=date(2029, 2, 28),
        day_count=dcc,
    )
    settle = date(2025, 5, 10)
    y = Decimal("0.0645")
    res = price_bond(bond, settle, y)
    t = year_fraction(settle, bond.maturity_date, dcc, frequency=Frequency.ZERO)
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        expected = bond.face_value / ((Decimal("1") + y) ** t)
    assert res.accrued_interest == Decimal("0")
    assert abs(res.dirty_price - expected) < Decimal("1e-40")
    assert res.clean_price == res.dirty_price


def test_strict_monotonicity_in_yield_including_negative_and_high() -> None:
    """Price is strictly monotonically decreasing across negative, zero, normal, and extreme yields."""
    bond = BondTermSheet(
        bond_id="MONO",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2034, 1, 15),
    )
    yields = [Decimal("-0.50"), Decimal("-0.05"), Decimal("0"), Decimal("0.05"), Decimal("0.50"), Decimal("2.50")]
    prices = [price_bond(bond, date(2025, 3, 1), y).dirty_price for y in yields]
    assert all(prices[i] > prices[i + 1] for i in range(len(prices) - 1))


@pytest.mark.parametrize(
    "y_true",
    [Decimal("-0.08"), Decimal("-0.005"), Decimal("0"), Decimal("0.0725"), Decimal("0.45"), Decimal("1.80")],
)
def test_price_ytm_price_round_trip_precision(y_true: Decimal) -> None:
    """Price -> YTM -> Price round-trips well within 1e-10 across negative and high yields."""
    bond = BondTermSheet(
        bond_id="ROUNDTRIP",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.065"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2034, 1, 15),
        stub_rule=StubRule.SHORT_FIRST,
    )
    settle = date(2025, 4, 2)
    p1 = price_bond(bond, settle, y_true)
    solved_y = solve_ytm(bond, settle, p1.clean_price, price_type="clean")
    p2 = price_bond(bond, settle, solved_y)
    assert abs(solved_y - y_true) < Decimal("1e-13")
    assert abs(p2.clean_price - p1.clean_price) < Decimal("1e-12")


def test_pv_sum_equals_dirty_price_exactly_in_decimal() -> None:
    """Sum of discounted cash flows equals dirty price identically in Decimal."""
    steps = make_level_amortizing_schedule(
        [date(2025, 6, 15), date(2025, 12, 15), date(2026, 6, 15), date(2026, 12, 15)],
        Decimal("10000"),
    )
    bond = BondTermSheet(
        bond_id="AMORT_PV",
        face_value=Decimal("10000"),
        coupon_rate=Decimal("0.0825"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 12, 15),
        maturity_date=date(2026, 12, 15),
        structure=StructureType.AMORTIZING,
        amortization_schedule=steps,
    )
    settle = date(2025, 3, 10)
    y = Decimal("0.0775")
    prep = prepare_cash_flows(bond, settle)
    dirty, _, pvs = discount_cash_flows(prep, y)
    res = price_bond(bond, settle, y)
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        assert sum(pvs, Decimal("0")) == dirty
    assert res.pv_sum_check == res.dirty_price


def test_accrued_interest_bounds_and_ex_coupon_settlement() -> None:
    """Accrued interest is 0 on coupon dates, bounded by one coupon, and negative in ex-coupon window."""
    bond = BondTermSheet(
        bond_id="EX_COUPON_GSEC",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.08"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2028, 1, 15),
        day_count=DayCountConvention.ACT_365F,
        ex_coupon_days=7,
    )
    one_coupon = Decimal("4")  # 100 * 0.08 / 2

    # On coupon date -> accrued == 0
    on_cpn = price_bond(bond, date(2025, 1, 15), Decimal("0.07"))
    assert on_cpn.accrued_interest == Decimal("0")
    assert not on_cpn.is_ex_coupon

    # Mid-period -> 0 < accrued < one_coupon
    mid = price_bond(bond, date(2025, 4, 15), Decimal("0.07"))
    assert Decimal("0") < mid.accrued_interest < one_coupon
    assert not mid.is_ex_coupon

    # Exact ex-coupon date (2025-07-15 - 7 days = 2025-07-08) -> negative accrued, bounded by one coupon
    ex_dt = date(2025, 7, 15) - timedelta(days=7)
    before_ex = price_bond(bond, ex_dt - timedelta(days=1), Decimal("0.07"))
    on_ex = price_bond(bond, ex_dt, Decimal("0.07"))
    assert not before_ex.is_ex_coupon
    assert on_ex.is_ex_coupon
    assert -one_coupon < on_ex.accrued_interest < Decimal("0")
    assert abs(on_ex.accrued_interest) <= one_coupon
    # Dirty price drops by ~1 coupon on ex-date while clean price stays smooth!
    assert abs(before_ex.clean_price - on_ex.clean_price) < Decimal("0.05")
    assert (before_ex.dirty_price - on_ex.dirty_price) > Decimal("3.5")


def test_callable_ytc_ytw_and_extreme_maturities() -> None:
    """Callable bond YTW = min(YTM, min YTC); 1-day and 100-year bonds round-trip cleanly."""
    callable_bond = BondTermSheet(
        bond_id="CALLABLE_CORP",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.09"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2023, 1, 15),
        maturity_date=date(2033, 1, 15),
        call_schedule=(
            OptionPoint(date(2027, 1, 15), Decimal("102")),
            OptionPoint(date(2029, 1, 15), Decimal("101")),
        ),
        put_schedule=(OptionPoint(date(2028, 1, 15), Decimal("100")),),
    )
    # High clean price (108) -> YTC should be much lower than YTM -> YTW == YTC
    res = price_from_market_price(callable_bond, date(2025, 1, 15), Decimal("108"), price_type="clean")
    assert res.ytc is not None and res.ytp is not None and res.ytw is not None
    assert res.ytc < res.ytm
    assert res.ytw == res.ytc

    # 1-day maturity round-trip
    one_day = BondTermSheet(
        bond_id="ONE_DAY",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.ANNUAL,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2025, 1, 2),
        day_count=DayCountConvention.ACT_365F,
    )
    p_1d = price_bond(one_day, date(2025, 1, 1), Decimal("0.06"))
    y_1d = solve_ytm(one_day, date(2025, 1, 1), p_1d.clean_price)
    assert abs(y_1d - Decimal("0.06")) < Decimal("1e-12")

    # 100-year bond round-trip
    century = BondTermSheet(
        bond_id="CENTURY_100Y",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2125, 1, 15),
    )
    p_100 = price_bond(century, date(2025, 4, 1), Decimal("0.045"))
    y_100 = solve_ytm(century, date(2025, 4, 1), p_100.clean_price)
    assert abs(y_100 - Decimal("0.045")) < Decimal("1e-12")


def test_pricing_invalid_inputs_fail_loudly() -> None:
    bond = BondTermSheet(
        bond_id="ERR_TEST",
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
    )
    with pytest.raises(InvalidMarketDataError):
        price_bond(bond, date(2026, 1, 15), Decimal("0.05"))  # settlement == maturity
    with pytest.raises(InvalidMarketDataError):
        price_bond(bond, date(2025, 1, 15), Decimal("-2.0"))  # at/below compounding pole -m=-2
    with pytest.raises(InvalidPriceError):
        solve_ytm(bond, date(2025, 1, 15), Decimal("-10"), price_type="dirty")
    with pytest.raises(YieldConvergenceError):
        solve_ytm(bond, date(2025, 1, 15), Decimal("1e100"), price_type="dirty")
