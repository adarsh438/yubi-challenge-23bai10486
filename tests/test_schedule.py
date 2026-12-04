"""Cash-flow schedule generator tests covering EOM, stubs, holidays, and extremes."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

import pytest

from bond_engine.calendar import BusinessDayConvention
from bond_engine.errors import ScheduleGenerationError
from bond_engine.models import (
    BondTermSheet,
    DayCountConvention,
    Frequency,
    StructureType,
    StubRule,
    make_level_amortizing_schedule,
)
from bond_engine.schedule import ScheduleCache, generate_schedule


def test_eom_leap_year_schedule_preserves_anchor() -> None:
    # Semi-annual bond maturing 2026-02-28 with EOM=True should hit 2024-02-29, 2024-08-31, 2025-02-28, 2025-08-31
    bond = BondTermSheet(
        bond_id="EOM_LEAP",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 2, 29),
        maturity_date=date(2026, 2, 28),
        day_count=DayCountConvention.ACT_ACT_ICMA,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        end_of_month=True,
    )
    sched = generate_schedule(bond, cache=None)
    ends = [cf.accrual_end for cf in sched.cash_flows]
    assert ends == [
        date(2024, 8, 31),
        date(2025, 2, 28),
        date(2025, 8, 31),
        date(2026, 2, 28),
    ]
    assert all(not cf.is_stub for cf in sched.cash_flows)


def test_non_eom_day30_no_february_drift() -> None:
    # Day-30 monthly bond spanning Feb must stay on the 30th in March/January, NOT drift to 28th or 31st!
    bond = BondTermSheet(
        bond_id="DAY30_ANCHOR",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.MONTHLY,
        issue_date=date(2024, 12, 30),
        maturity_date=date(2025, 4, 30),
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        end_of_month=True,  # Apr 30 IS EOM, wait: test end_of_month=False for Day 30!
    )
    bond_no_eom = BondTermSheet(
        bond_id="DAY30_ANCHOR_NO_EOM",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.MONTHLY,
        issue_date=date(2024, 12, 30),
        maturity_date=date(2025, 3, 30),
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        end_of_month=False,
    )
    sched = generate_schedule(bond_no_eom, cache=None)
    assert [cf.accrual_end for cf in sched.cash_flows] == [
        date(2025, 1, 30),
        date(2025, 2, 28),
        date(2025, 3, 30),
    ]
    assert bond.issue_date < bond.maturity_date


def test_nse_holiday_maturity_roll() -> None:
    # 2025-08-15 is Independence Day (NSE holiday, Friday); 16-17 weekend -> rolls Following to Mon 2025-08-18
    bond = BondTermSheet(
        bond_id="IN_GSEC_HOL",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 8, 15),
        maturity_date=date(2025, 8, 15),
        calendar_id="INDIA_NSE",
        business_day_convention=BusinessDayConvention.FOLLOWING,
    )
    sched = generate_schedule(bond, cache=None)
    assert sched.cash_flows[-1].accrual_end == date(2025, 8, 15)
    assert sched.cash_flows[-1].payment_date == date(2025, 8, 18)


def test_short_long_first_last_stubs() -> None:
    # Short first stub (4 months): 2024-03-01 to 2024-07-01, then 2025-01-01
    b_sf = BondTermSheet(
        bond_id="SF",
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 3, 1),
        maturity_date=date(2025, 1, 1),
        stub_rule=StubRule.SHORT_FIRST,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    s_sf = generate_schedule(b_sf, cache=None)
    assert [cf.accrual_end for cf in s_sf.cash_flows] == [date(2024, 7, 1), date(2025, 1, 1)]
    assert s_sf.cash_flows[0].is_stub is True
    assert s_sf.cash_flows[1].is_stub is False

    # Long first stub (10 months): 2024-03-01 to 2025-01-01, then 2025-07-01
    b_lf = BondTermSheet(
        bond_id="LF",
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 3, 1),
        maturity_date=date(2025, 7, 1),
        stub_rule=StubRule.LONG_FIRST,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    s_lf = generate_schedule(b_lf, cache=None)
    assert [cf.accrual_end for cf in s_lf.cash_flows] == [date(2025, 1, 1), date(2025, 7, 1)]
    assert s_lf.cash_flows[0].is_stub is True
    assert s_lf.cash_flows[0].period_fraction > Decimal("1")

    # Short last stub (3 months): 2024-01-01 -> 2024-07-01 -> 2024-10-01
    b_sl = BondTermSheet(
        bond_id="SL",
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 1),
        maturity_date=date(2024, 10, 1),
        stub_rule=StubRule.SHORT_LAST,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    s_sl = generate_schedule(b_sl, cache=None)
    assert [cf.accrual_end for cf in s_sl.cash_flows] == [date(2024, 7, 1), date(2024, 10, 1)]
    assert s_sl.cash_flows[-1].is_stub is True

    # Long last stub (9 months): 2024-01-01 -> 2024-07-01 -> 2025-04-01
    b_ll = BondTermSheet(
        bond_id="LL",
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 1),
        maturity_date=date(2025, 4, 1),
        stub_rule=StubRule.LONG_LAST,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    s_ll = generate_schedule(b_ll, cache=None)
    assert [cf.accrual_end for cf in s_ll.cash_flows] == [date(2024, 7, 1), date(2025, 4, 1)]
    assert s_ll.cash_flows[-1].is_stub is True
    assert s_ll.cash_flows[-1].period_fraction > Decimal("1")

    with pytest.raises(ScheduleGenerationError):
        generate_schedule(
            BondTermSheet(
                bond_id="NO_STUB_FAIL",
                coupon_rate=Decimal("0.06"),
                frequency=Frequency.SEMI_ANNUAL,
                issue_date=date(2024, 3, 1),
                maturity_date=date(2025, 1, 1),
                stub_rule=StubRule.NONE,
            ),
            cache=None,
        )


def test_one_day_and_100_year_schedules() -> None:
    one_day = BondTermSheet(
        bond_id="1D",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.ANNUAL,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2025, 1, 2),
        day_count=DayCountConvention.ACT_365F,
    )
    s_1d = generate_schedule(one_day, cache=None)
    assert len(s_1d.cash_flows) == 1
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        expected_1d = Decimal("100") * Decimal("0.05") / Decimal(365)
    assert s_1d.cash_flows[0].coupon_amount == expected_1d

    century = BondTermSheet(
        bond_id="100Y",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.MONTHLY,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2125, 1, 15),
    )
    s_100y = generate_schedule(century, cache=None)
    assert len(s_100y.cash_flows) == 1200
    assert s_100y.cash_flows[-1].principal_amount == Decimal("1000")


def test_amortizing_schedule_and_cache() -> None:
    dates = [date(2025, 1, 15), date(2026, 1, 15), date(2027, 1, 15), date(2028, 1, 15)]
    steps = make_level_amortizing_schedule(dates, Decimal("1000"))
    bond = BondTermSheet(
        bond_id="AMORT_4Y",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=Frequency.ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2028, 1, 15),
        structure=StructureType.AMORTIZING,
        amortization_schedule=steps,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    cache = ScheduleCache(maxsize=16)
    s1 = generate_schedule(bond, cache=cache)
    s2 = generate_schedule(bond, cache=cache)
    assert s1 == s2
    assert cache.stats().misses == 1
    assert cache.stats().hits == 1
    # Coupons decline proportionally as principal amortizes: 80, 60, 40, 20
    assert [cf.coupon_amount for cf in s1.cash_flows] == [
        Decimal("80"),
        Decimal("60"),
        Decimal("40"),
        Decimal("20"),
    ]
    assert sum(cf.principal_amount for cf in s1.cash_flows) == Decimal("1000")
