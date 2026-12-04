"""Parity-tested vectorized fast path."""

from __future__ import annotations

from bond_engine.fast_path.vectorized import (
    DEFAULT_BATCH_CACHE,
    CompiledBondVectors,
    FastBatchResult,
    GeometryBatchCache,
    price_batch_fast,
    price_compiled_tensors,
    solve_batch_ytm_fast,
    solve_ytm_compiled_tensors,
)

__all__ = [
    "CompiledBondVectors",
    "DEFAULT_BATCH_CACHE",
    "FastBatchResult",
    "GeometryBatchCache",
    "price_batch_fast",
    "price_compiled_tensors",
    "solve_batch_ytm_fast",
    "solve_ytm_compiled_tensors",
]
