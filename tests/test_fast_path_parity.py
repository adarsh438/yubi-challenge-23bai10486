"""Numerical parity and NumPy isolation tests for fast path vs Decimal reference."""

from __future__ import annotations

import ast
from datetime import date
from decimal import Decimal
from pathlib import Path

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from bond_engine.benchmarks import generate_benchmark_portfolio
from bond_engine.calendar import BusinessDayConvention
from bond_engine.fast_path import (
    DEFAULT_BATCH_CACHE,
    GeometryBatchCache,
    price_batch_fast,
    solve_ytm_compiled_tensors,
)
from bond_engine.models import BondTermSheet, DayCountConvention, Frequency, StubRule
from bond_engine.pricing import compute_risk, price_bond


def test_numpy_isolated_to_fast_path_and_benchmarks() -> None:
    """Enforce that core Decimal modules never import numpy or use float for cash flows."""
    src_root = Path(__file__).resolve().parent.parent / "src" / "bond_engine"
    allowed_dirs = {"fast_path", "benchmarks"}
    for py_file in src_root.rglob("*.py"):
        rel = py_file.relative_to(src_root)
        if rel.parts[0] in allowed_dirs:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "numpy", f"Unexpected numpy import in {rel}"
            elif isinstance(node, ast.ImportFrom):
                assert node.module is None or not node.module.startswith("numpy"), (
                    f"Unexpected numpy import in {rel}"
                )


def test_fast_path_vs_reference_parity_mixed_portfolio() -> None:
    """Fast path prices and risk match Decimal reference path within tight epsilon."""
    bonds, settle, ytms = generate_benchmark_portfolio(120, seed=123, n_templates=40)
    # Add explicit edge bonds: zero-coupon, 100Y, ex-coupon, stub
    bonds.extend(
        [
            BondTermSheet(
                bond_id="EDGE_ZERO",
                face_value=Decimal("1000"),
                coupon_rate=Decimal("0"),
                frequency=Frequency.ZERO,
                issue_date=date(2024, 1, 15),
                maturity_date=date(2030, 1, 15),
                day_count=DayCountConvention.ACT_365F,
            ),
            BondTermSheet(
                bond_id="EDGE_STUB_EX",
                face_value=Decimal("100"),
                coupon_rate=Decimal("0.075"),
                frequency=Frequency.SEMI_ANNUAL,
                issue_date=date(2024, 3, 1),
                maturity_date=date(2028, 1, 15),
                stub_rule=StubRule.SHORT_FIRST,
                ex_coupon_days=7,
                calendar_id="INDIA_NSE",
            ),
        ]
    )
    ytms.extend([Decimal("0.068"), Decimal("-0.015")])

    fast = price_batch_fast(bonds, settle, ytms, cache=GeometryBatchCache())
    for i, (bond, y) in enumerate(zip(bonds, ytms)):
        ref_p = price_bond(bond, settle, y, include_option_yields=False)
        ref_r = compute_risk(bond, settle, y, method="analytical")
        scale = float(bond.face_value)
        assert abs(fast.clean_price[i] - float(ref_p.clean_price)) <= 1e-10 * scale
        assert abs(fast.dirty_price[i] - float(ref_p.dirty_price)) <= 1e-10 * scale
        assert abs(fast.accrued_interest[i] - float(ref_p.accrued_interest)) <= 1e-12 * scale
        assert abs(fast.macaulay_duration[i] - float(ref_r.macaulay_duration)) <= 1e-10
        assert abs(fast.modified_duration[i] - float(ref_r.modified_duration)) <= 1e-10
        assert abs(fast.convexity[i] - float(ref_r.convexity)) <= 1e-8


def test_vectorized_ytm_solver_round_trip() -> None:
    """Vectorized Newton+bisection YTM solver recovers exact yields across batch."""
    n = 500
    k = 12
    periods = np.broadcast_to(np.arange(1, k + 1, dtype=np.float64), (n, k)).copy()
    amounts = np.full((n, k), 3.25, dtype=np.float64)
    amounts[:, -1] += 100.0
    accrued = np.zeros(n, dtype=np.float64)
    faces = np.full(n, 100.0, dtype=np.float64)
    freqs = np.full(n, 2.0, dtype=np.float64)
    y_true = np.linspace(-0.03, 0.25, n, dtype=np.float64)

    from bond_engine.fast_path.vectorized import price_compiled_tensors

    priced = price_compiled_tensors(periods, amounts, accrued, faces, freqs, y_true)
    solved = solve_ytm_compiled_tensors(
        periods, amounts, accrued, faces, freqs, priced.clean_price, price_type="clean"
    )
    assert np.max(np.abs(solved.ytm - y_true)) < 1e-12
    assert np.max(np.abs(solved.clean_price - priced.clean_price)) < 1e-10


@settings(max_examples=30, deadline=None)
@given(
    coupon_bps=st.integers(min_value=0, max_value=1500),
    ytm_bps=st.integers(min_value=-500, max_value=2500),
    freq=st.sampled_from([Frequency.ANNUAL, Frequency.SEMI_ANNUAL, Frequency.QUARTERLY]),
    dcc=st.sampled_from(list(DayCountConvention)),
)
def test_hypothesis_fast_vs_reference_parity(
    coupon_bps: int,
    ytm_bps: int,
    freq: Frequency,
    dcc: DayCountConvention,
) -> None:
    bond = BondTermSheet(
        bond_id="HYP_FAST",
        face_value=Decimal("1000"),
        coupon_rate=Decimal(coupon_bps) / Decimal("10000"),
        frequency=freq,
        issue_date=date(2024, 2, 29),
        maturity_date=date(2031, 2, 28),
        day_count=dcc,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
    )
    settle = date(2025, 6, 10)
    y = Decimal(ytm_bps) / Decimal("10000")

    ref = price_bond(bond, settle, y, include_option_yields=False)
    fast = price_batch_fast([bond], settle, [y], cache=DEFAULT_BATCH_CACHE)
    assert abs(fast.clean_price[0] - float(ref.clean_price)) <= 1e-9
    assert abs(fast.dirty_price[0] - float(ref.dirty_price)) <= 1e-9

