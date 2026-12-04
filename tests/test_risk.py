"""Risk metric verification: analytical vs central finite-difference parity."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from bond_engine.models import (
    BondTermSheet,
    DayCountConvention,
    Frequency,
    StructureType,
    make_level_amortizing_schedule,
)
from bond_engine.pricing import compute_risk


@pytest.mark.parametrize(
    "freq,y",
    [
        (Frequency.ANNUAL, Decimal("0.06")),
        (Frequency.SEMI_ANNUAL, Decimal("0.075")),
        (Frequency.QUARTERLY, Decimal("-0.015")),
        (Frequency.MONTHLY, Decimal("0.12")),
        (Frequency.ZERO, Decimal("0.055")),
    ],
)
def test_analytical_vs_finite_difference_risk_parity(freq: Frequency, y: Decimal) -> None:
    """Analytical duration, convexity, and DV01 match central finite differences."""
    bond = BondTermSheet(
        bond_id=f"RISK_{freq.name}",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0") if freq == Frequency.ZERO else Decimal("0.06"),
        frequency=freq,
        issue_date=date(2023, 3, 15),
        maturity_date=date(2033, 3, 15),
        day_count=DayCountConvention.ACT_ACT_ICMA,
    )
    settle = date(2025, 5, 20)
    ana = compute_risk(bond, settle, y, method="analytical")
    fd = compute_risk(bond, settle, y, method="finite_diff", bump=Decimal("1e-6"))

    assert abs(ana.macaulay_duration - fd.macaulay_duration) < Decimal("1e-8")
    assert abs(ana.modified_duration - fd.modified_duration) < Decimal("1e-8")
    assert abs(ana.convexity - fd.convexity) < Decimal("1e-5")
    assert abs(ana.dv01 - fd.dv01) < Decimal("1e-9")


def test_amortizing_bond_risk_parity_and_shorter_duration() -> None:
    dates = [date(2025, 1, 15), date(2026, 1, 15), date(2027, 1, 15), date(2028, 1, 15)]
    steps = make_level_amortizing_schedule(dates, Decimal("1000"))
    amort = BondTermSheet(
        bond_id="AMORT_RISK",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        frequency=Frequency.ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2028, 1, 15),
        structure=StructureType.AMORTIZING,
        amortization_schedule=steps,
    )
    bullet = BondTermSheet(
        bond_id="BULLET_RISK",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        frequency=Frequency.ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2028, 1, 15),
    )
    settle = date(2024, 4, 1)
    y = Decimal("0.07")
    r_amort_ana = compute_risk(amort, settle, y, method="analytical")
    r_amort_fd = compute_risk(amort, settle, y, method="finite_diff")
    r_bullet = compute_risk(bullet, settle, y, method="analytical")

    assert abs(r_amort_ana.modified_duration - r_amort_fd.modified_duration) < Decimal("1e-8")
    assert abs(r_amort_ana.convexity - r_amort_fd.convexity) < Decimal("1e-5")
    assert r_amort_ana.macaulay_duration < r_bullet.macaulay_duration

