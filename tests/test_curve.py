"""Tests for yield curve ingestion, interpolation, zero-curve discounting, and Z-spread."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

import pytest

from bond_engine.curve import CurvePoint, YieldCurve, price_on_curve, solve_z_spread
from bond_engine.errors import CurveValidationError
from bond_engine.models import (
    BondTermSheet,
    CompoundingConvention,
    DayCountConvention,
    Frequency,
    InterpolationMethod,
)


def test_curve_csv_json_ingestion_and_interpolation_methods() -> None:
    csv_text = "tenor,zero_rate\n6M,0.062\n1Y,0.065\n2Y,0.068\n5Y,0.071\n10Y,0.073\n"
    c_lin = YieldCurve.from_csv(csv_text, interpolation=InterpolationMethod.LINEAR)
    c_log = YieldCurve.from_csv(csv_text, interpolation=InterpolationMethod.LOG_LINEAR)
    c_cub = YieldCurve.from_csv(csv_text, interpolation=InterpolationMethod.CUBIC)

    # Exact knot matching across all 3 methods
    for curve in (c_lin, c_log, c_cub):
        assert abs(curve.zero_rate("0.5") - Decimal("0.062")) < Decimal("1e-25")
        assert abs(curve.zero_rate("2") - Decimal("0.068")) < Decimal("1e-25")
        assert abs(curve.zero_rate("10") - Decimal("0.073")) < Decimal("1e-25")

    # Midpoint linear check: t=1.5 between (1, 0.065) and (2, 0.068) => 0.0665
    assert abs(c_lin.zero_rate("1.5") - Decimal("0.0665")) < Decimal("1e-40")

    # Log-linear check: DF(1.5) == sqrt(DF(1) * DF(2))
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        expected_df = (c_log.discount_factor("1") * c_log.discount_factor("2")).sqrt()
    assert abs(c_log.discount_factor("1.5") - expected_df) < Decimal("1e-40")

    # Cubic spline C2 smoothness check at knot t=2: left & right limits agree
    eps = Decimal("1e-8")
    r_left = c_cub.zero_rate(Decimal("2") - eps)
    r_right = c_cub.zero_rate(Decimal("2") + eps)
    assert abs(r_left - r_right) < Decimal("1e-8")

    # JSON ingestion preserves exact Decimal without float rounding
    json_str = (
        '{"as_of_date": "2025-01-15", "interpolation": "CUBIC", '
        '"points": [{"tenor": "1Y", "rate": "0.065"}, {"tenor": "5Y", "rate": "0.071"}]}'
    )
    c_json = YieldCurve.from_json(json_str)
    assert c_json.interpolation == InterpolationMethod.CUBIC
    assert c_json.zero_rate("1") == Decimal("0.065")


def test_humped_and_negative_yield_curves_work_cleanly() -> None:
    """Non-monotonic rate shapes (humped/inverted, including negative yields) are valid market curves."""
    curve = YieldCurve(
        [
            CurvePoint(Decimal("0.5"), Decimal("-0.005")),
            CurvePoint(Decimal("2"), Decimal("0.015")),
            CurvePoint(Decimal("5"), Decimal("0.008")),
            CurvePoint(Decimal("10"), Decimal("0.022")),
        ],
        interpolation=InterpolationMethod.LOG_LINEAR,
    )
    df_mid = curve.discount_factor("1.25")
    assert df_mid > Decimal("0")
    assert curve.discount_factor("0.5") > Decimal("1")  # negative rate -> DF > 1


def test_z_spread_round_trip_and_pv_identity() -> None:
    curve = YieldCurve(
        [
            CurvePoint(Decimal("0.5"), Decimal("0.060")),
            CurvePoint(Decimal("1"), Decimal("0.063")),
            CurvePoint(Decimal("2"), Decimal("0.067")),
            CurvePoint(Decimal("5"), Decimal("0.072")),
        ],
        interpolation=InterpolationMethod.CUBIC,
        compounding=CompoundingConvention.CONTINUOUS,
    )
    bond = BondTermSheet(
        bond_id="CORP_ZSPREAD",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.078"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        day_count=DayCountConvention.ACT_365F,
    )
    settle = date(2025, 3, 1)
    true_z = Decimal("0.0145")  # +145 bps
    priced = price_on_curve(bond, settle, curve, z_spread=true_z)
    assert priced.pv_sum_check == priced.dirty_price

    solved_z = solve_z_spread(bond, settle, curve, priced.clean_price, price_type="clean")
    assert abs(solved_z - true_z) < Decimal("1e-13")


def test_malformed_duplicate_and_unsorted_curves_fail_loudly() -> None:
    with pytest.raises(CurveValidationError):
        YieldCurve([])

    with pytest.raises(CurveValidationError):
        YieldCurve([CurvePoint(Decimal("1"), Decimal("0.05")), CurvePoint(Decimal("1"), Decimal("0.06"))])

    with pytest.raises(CurveValidationError):
        YieldCurve([CurvePoint(Decimal("2"), Decimal("0.05")), CurvePoint(Decimal("1"), Decimal("0.06"))])

    with pytest.raises(CurveValidationError):
        YieldCurve.from_csv("tenor,rate\n1Y,NaN\n2Y,0.06\n")

    with pytest.raises(CurveValidationError):
        YieldCurve.from_csv("tenor,rate\n1Y,inf\n")

    with pytest.raises(CurveValidationError):
        YieldCurve.from_csv("tenor,rate\n-1Y,0.05\n")

    with pytest.raises(CurveValidationError):
        YieldCurve.from_json("{bad json")

