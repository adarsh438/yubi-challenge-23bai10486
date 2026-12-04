"""Bond pricing, yield solvers, and risk calculations."""

from __future__ import annotations

from bond_engine.pricing.decimal_pricer import (
    PreparedCashFlows,
    discount_cash_flows,
    prepare_cash_flows,
    price_bond,
    price_from_prepared,
)
from bond_engine.pricing.risk import compute_risk, compute_risk_from_prepared
from bond_engine.pricing.solvers import (
    compute_option_yields,
    price_from_market_price,
    solve_yield_from_prepared,
    solve_ytm,
)

__all__ = [
    "PreparedCashFlows",
    "compute_option_yields",
    "compute_risk",
    "compute_risk_from_prepared",
    "discount_cash_flows",
    "prepare_cash_flows",
    "price_bond",
    "price_from_market_price",
    "price_from_prepared",
    "solve_yield_from_prepared",
    "solve_ytm",
]

