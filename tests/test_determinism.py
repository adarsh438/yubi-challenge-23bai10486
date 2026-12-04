"""Determinism tests: same inputs produce byte-identical output across 5 independent runs."""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

from bond_engine.benchmarks import generate_benchmark_portfolio
from bond_engine.curve import CurvePoint, YieldCurve, price_on_curve
from bond_engine.elasticity import DemandModelType, OrderBookPoint, analyze_demand
from bond_engine.fast_path import GeometryBatchCache, price_batch_fast
from bond_engine.models import BondTermSheet, Frequency, InterpolationMethod
from bond_engine.pricing import compute_risk, price_bond
from bond_engine.schedule import ScheduleCache


def test_five_run_byte_identical_determinism_fast_batch() -> None:
    """Fast vectorized batch yields byte-identical output across 5 runs (fresh caches)."""
    bonds, settle, ytms = generate_benchmark_portfolio(1000, seed=77, n_templates=50)
    digests: list[str] = []
    for _ in range(5):
        res = price_batch_fast(
            bonds,
            settle,
            ytms,
            cache=GeometryBatchCache(),
            schedule_cache=ScheduleCache(),
        )
        digests.append(hashlib.sha256(res.checksum_bytes()).hexdigest())
    assert len(set(digests)) == 1


def test_five_run_byte_identical_determinism_decimal_curve_and_elasticity() -> None:
    """Reference Decimal pricer, risk, curve Z-spread, and elasticity are byte-identical over 5 runs."""
    bond = BondTermSheet(
        bond_id="DET_BOND",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.0725"),
        frequency=Frequency.SEMI_ANNUAL,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2030, 1, 15),
        calendar_id="INDIA_NSE",
    )
    settle = date(2025, 3, 18)
    curve = YieldCurve(
        [
            CurvePoint(Decimal("0.5"), Decimal("0.061")),
            CurvePoint(Decimal("2"), Decimal("0.066")),
            CurvePoint(Decimal("5"), Decimal("0.071")),
        ],
        interpolation=InterpolationMethod.CUBIC,
    )
    book = [
        OrderBookPoint(price=Decimal("97"), quantity=Decimal("820")),
        OrderBookPoint(price=Decimal("99"), quantity=Decimal("640")),
        OrderBookPoint(price=Decimal("101"), quantity=Decimal("410")),
        OrderBookPoint(price=Decimal("103"), quantity=Decimal("220")),
    ]

    snapshots: list[str] = []
    for _ in range(5):
        pr = price_bond(bond, settle, Decimal("0.068"), cache=ScheduleCache())
        rk = compute_risk(bond, settle, Decimal("0.068"), cache=ScheduleCache())
        cp = price_on_curve(bond, settle, curve, z_spread=Decimal("0.009"), cache=ScheduleCache())
        el = analyze_demand(
            book,
            target_price=Decimal("100"),
            model_type=DemandModelType.LOGIT,
            term_sheet=bond,
            settlement_date=settle,
        )
        payload = "|".join(
            [
                str(pr.clean_price),
                str(pr.dirty_price),
                str(pr.accrued_interest),
                str(rk.modified_duration),
                str(rk.convexity),
                str(cp.clean_price),
                str(el.optimal_price),
                str(el.price_elasticity),
                str(el.max_revenue),
            ]
        )
        snapshots.append(payload)

    assert len(set(snapshots)) == 1

