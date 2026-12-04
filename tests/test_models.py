"""Tests for BondTermSheet validation and Decimal enforcement."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from bond_engine.errors import InvalidTermSheetError, ValidationError
from bond_engine.models import (
    AmortizationStep,
    BondTermSheet,
    Frequency,
    OptionPoint,
    StructureType,
    make_level_amortizing_schedule,
    to_decimal,
)


def test_float_and_nan_rejected() -> None:
    with pytest.raises(ValidationError):
        to_decimal(100.5)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        to_decimal("NaN")
    with pytest.raises(ValidationError):
        to_decimal("Infinity")
    with pytest.raises(ValidationError):
        to_decimal(True)  # type: ignore[arg-type]


def test_valid_bullet_and_amortizing_term_sheets() -> None:
    bullet = BondTermSheet(
        bond_id="IN0020240019",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.0725"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        calendar_id="INDIA_NSE",
    )
    assert bullet.face_value == Decimal("1000")

    amort_steps = make_level_amortizing_schedule(
        [date(2025, 1, 15), date(2026, 1, 15), date(2027, 1, 15)],
        Decimal("1000"),
    )
    amort_bond = BondTermSheet(
        bond_id="AMORT001",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=Frequency.ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2027, 1, 15),
        structure=StructureType.AMORTIZING,
        amortization_schedule=amort_steps,
    )
    assert sum(s.principal_amount for s in amort_bond.amortization_schedule) == Decimal("1000")


def test_invalid_term_sheets_fail_loudly() -> None:
    with pytest.raises(InvalidTermSheetError):
        BondTermSheet(
            bond_id="",
            issue_date=date(2024, 1, 1),
            maturity_date=date(2025, 1, 1),
        )

    with pytest.raises(InvalidTermSheetError):
        BondTermSheet(
            bond_id="BAD_DATES",
            issue_date=date(2025, 1, 1),
            maturity_date=date(2025, 1, 1),
        )

    with pytest.raises(InvalidTermSheetError):
        BondTermSheet(
            bond_id="BAD_ZERO",
            coupon_rate=Decimal("0.05"),
            frequency=Frequency.ZERO,
            issue_date=date(2024, 1, 1),
            maturity_date=date(2025, 1, 1),
        )

    with pytest.raises(InvalidTermSheetError):
        BondTermSheet(
            bond_id="BAD_AMORT",
            face_value=Decimal("100"),
            coupon_rate=Decimal("0.05"),
            frequency=Frequency.ANNUAL,
            issue_date=date(2024, 1, 1),
            maturity_date=date(2026, 1, 1),
            structure=StructureType.AMORTIZING,
            amortization_schedule=(
                AmortizationStep(date(2025, 1, 1), Decimal("40")),
                AmortizationStep(date(2026, 1, 1), Decimal("40")),
            ),
        )

    with pytest.raises(InvalidTermSheetError):
        BondTermSheet(
            bond_id="BAD_CALL",
            issue_date=date(2024, 1, 1),
            maturity_date=date(2026, 1, 1),
            call_schedule=(OptionPoint(date(2023, 1, 1), Decimal("100")),),
        )

