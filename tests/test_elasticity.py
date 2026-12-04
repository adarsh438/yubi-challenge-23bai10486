"""Tests for bond price elasticity of demand and |elasticity| = 1 optimality."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from bond_engine.elasticity import (
    DemandModelType,
    OrderBookPoint,
    analyze_demand,
    load_order_book_csv,
)
from bond_engine.errors import ElasticityFitError
from bond_engine.models import BondTermSheet, Frequency


def _synthetic_logit_book() -> list[OrderBookPoint]:
    # Exact synthetic logit order book: M = 1000, alpha = -15, beta = 0.15
    # Q(P) = 1000 / (1 + exp(-15 + 0.15 * P))
    from math import exp

    pts: list[OrderBookPoint] = []
    for p_int in [94, 96, 98, 100, 102, 104, 106]:
        q = 1000.0 / (1.0 + exp(-15.0 + 0.15 * p_int))
        pts.append(OrderBookPoint(price=Decimal(str(p_int)), quantity=Decimal(f"{q:.10f}")))
    return pts


@pytest.mark.parametrize(
    "model_type",
    [DemandModelType.LOGIT, DemandModelType.SEMI_LOG, DemandModelType.LINEAR],
)
def test_elasticity_negative_and_optimal_satisfies_unit_elasticity(model_type: DemandModelType) -> None:
    """Elasticity is negative for normal demand, and revenue-optimal P* satisfies |e(P*)| == 1."""
    book = _synthetic_logit_book()
    res = analyze_demand(book, target_price=Decimal("100"), model_type=model_type)

    assert res.price_elasticity < Decimal("0")
    assert res.has_interior_optimum is True
    assert abs(abs(res.elasticity_at_optimal) - Decimal("1")) < Decimal("1e-12")
    assert res.max_revenue >= res.expected_revenue

    # Verify sensitivity table revenue peaks at the optimal row
    opt_rows = [r for r in res.sensitivity_table if r.is_optimal]
    assert len(opt_rows) == 1
    for row in res.sensitivity_table:
        assert row.elasticity < Decimal("0")
        assert row.revenue <= res.max_revenue + Decimal("1e-12")


def test_constant_elasticity_and_yield_order_book() -> None:
    csv_data = "ytm,quantity\n0.060,250\n0.065,420\n0.070,630\n0.075,820\n0.080,930\n"
    book = load_order_book_csv(csv_data)
    bond = BondTermSheet(
        bond_id="ISSUE_ELAS",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.07"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2030, 1, 15),
    )
    settle = date(2025, 1, 15)

    res_logit = analyze_demand(
        book,
        target_price=Decimal("100"),
        model_type=DemandModelType.LOGIT,
        term_sheet=bond,
        settlement_date=settle,
    )
    assert res_logit.price_elasticity < Decimal("0")
    assert res_logit.yield_elasticity is not None and res_logit.yield_elasticity > Decimal("0")
    assert res_logit.optimal_ytm is not None
    assert abs(abs(res_logit.elasticity_at_optimal) - Decimal("1")) < Decimal("1e-12")

    res_iso = analyze_demand(
        book,
        target_price=Decimal("100"),
        model_type=DemandModelType.CONSTANT_ELASTICITY,
        term_sheet=bond,
        settlement_date=settle,
    )
    assert res_iso.price_elasticity < Decimal("0")
    assert res_iso.has_interior_optimum is False


def test_malformed_or_upward_sloping_order_book_fails_loudly() -> None:
    # Upward sloping demand (higher price -> higher quantity) violates normal demand
    bad_book = [
        OrderBookPoint(price=Decimal("95"), quantity=Decimal("100")),
        OrderBookPoint(price=Decimal("100"), quantity=Decimal("300")),
        OrderBookPoint(price=Decimal("105"), quantity=Decimal("500")),
    ]
    for mt in DemandModelType:
        with pytest.raises(ElasticityFitError):
            analyze_demand(bad_book, model_type=mt)

    with pytest.raises(ElasticityFitError):
        OrderBookPoint(price=Decimal("-5"), quantity=Decimal("10"))
    with pytest.raises(ElasticityFitError):
        OrderBookPoint(price=Decimal("100"), quantity=Decimal("0"))

