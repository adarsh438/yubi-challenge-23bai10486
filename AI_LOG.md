# AI Assistance Audit Log

This file records every flawed assumption, subtle numerical bug, or incorrect AI-generated intermediate draft encountered during development of the High-Precision Bond Pricing Engine, together with the technical diagnosis and fix.

## Tools Utilized
- Antigravity coding assistant (Gemini model) for architecture planning, implementation, test generation, profiling analysis, and documentation.
- Local toolchain: Python, `pytest`, `hypothesis`, `numpy`, `fastapi`, `cProfile`.

---

## Incident Log

### Incident 1 — `ACT/ACT ICMA` Long-Stub Detection Misclassification (M2)
- **Symptom / Flawed Logic**: In the initial draft of `_act_act_icma` (`src/bond_engine/schedule/day_count.py`), checking `if ref_start <= start and end <= ref_end:` classified any period inside `[ref_start, ref_end]` as a single regular period. When passed an 18-month ISDA long stub (`2023-02-01` to `2024-08-01`) with `ref_start=2023-02-01, ref_end=2024-08-01`, it computed `547/547 = 1.0` instead of splitting across notional regular periods (`1 + 182/366`).
- **Diagnosis & Fix**: Added explicit regularity verification (`add_months(ref_start, months, eom) == ref_end or add_months(ref_end, -months, eom) == ref_start`) before using single-period division. Irregular/long stubs now always decompose into backward/forward notional regular periods per ISDA 2006 §4.16(c), verified against the published ISDA long-stub value.

### Incident 2 — Non-EOM Anchor Drift Across February (M2)
- **Symptom / Flawed Logic**: Iterative month stepping (`cur = add_months(cur, -months)`) on a day-30 non-EOM bond (`2025-03-30 -> 2025-02-28 -> ...`) causes `2025-02-28` to look like month-end and drift subsequent dates to the 31st (`2025-01-31` instead of `2025-01-30`).
- **Diagnosis & Fix**: Anchored all schedule grids directly from the anchor date (`add_months(anchor, k * months, end_of_month=anchor_eom)`) rather than iteratively stepping from clamped intermediate dates.

### Incident 3 — Decimal Context Isolation Leakage in Exact Equality Checks (M2/M3)
- **Symptom / Flawed Logic**: The pricing engine evaluates internally inside `localcontext(prec=50)`, returning 50-digit `Decimal` values, while callers and test assertions operating in Python's default 28-digit global context saw mismatch at digit 28 (`Decimal(30)/Decimal(360)` and `sum(pvs)`).
- **Diagnosis & Fix**: Kept `localcontext(prec=50, rounding=ROUND_HALF_EVEN)` strictly scoped (avoiding mutating global `decimal.getcontext()`) and computed `pv_sum_check` inside the same 50-digit context so `pv_sum_check == dirty_price` holds identically without side effects.

### Incident 4 — Trillion-Dollar Price Near Compounding Pole in Solver Boundary Test (M3)
- **Symptom / Flawed Logic**: Expected `solve_ytm(..., target_price=Decimal("1e12"))` to raise `YieldConvergenceError`, assuming $10^{12}$ was unachievable. Because $(1 + y/m)^{-p} \to +\infty$ as $y \to -m^+$, our safeguarded Newton+bisection solver legitimately converged to $y \approx -1.99998$.
- **Diagnosis & Fix**: Verified the compounding-pole mathematics (`1e100` reaches the `1e-30` pole boundary guard cleanly) and tightened negative-price and pole-limit test assertions.

### Incident 5 — Benchmark Portfolio Generator Maturity < Settlement Date (M6)
- **Symptom / Flawed Logic**: Initial `generate_benchmark_portfolio` generated `issue_date=2020-01-15` with `mat_years=2` (`2022-01-15`) against `settlement_date=2025-04-15`, immediately failing settlement validation.
- **Diagnosis & Fix**: Adjusted benchmark maturity offsets to `6..25` years (`2026..2046`) so every generated instrument is strictly live at settlement.

### Incident 6 — Transcendental `Decimal ** Decimal` & Per-Bond Array Allocations in `cProfile` (M6)
- **Symptom / Flawed Logic**: `cProfile` revealed two severe hotspots: (a) `discount_cash_flows` executed 50-digit transcendental `base ** (-p_k)` on every regular period (`95%` of CPU time in reference pricing, limiting throughput to `~74 bonds/sec`); (b) `price_batch_fast` resolved cache entries and allocated `amounts` arrays per bond (`92%` Python overhead vs `8%` NumPy kernel).
- **Diagnosis & Fix**: Replaced regular unit-step exponentiation (`p_k - prev_p == 1`) with iterative `prev_df * inv_base` in `Decimal`, and grouped bullet bonds by structural geometry template before broadcasting notional/coupon scaling in NumPy.

### Incident 7 — FastAPI `/batch` Endpoint Leaking NumPy Import Outside Fast Path (M7)
- **Symptom / Flawed Logic**: Added an inline `import numpy as np` inside `src/bond_engine/api/app.py` to pad target-price batches for `solve_ytm_compiled_tensors`. Our AST isolation test (`test_numpy_isolated_to_fast_path_and_benchmarks`) immediately caught and failed on the boundary violation.
- **Diagnosis & Fix**: Encapsulated batched YTM solving cleanly inside `solve_batch_ytm_fast` in `src/bond_engine/fast_path/vectorized.py`, keeping `api/app.py` completely free of NumPy.



