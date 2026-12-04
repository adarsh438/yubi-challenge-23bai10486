**Submission Header:** Problem 1 – High-Precision Bond Pricing Engine  
**Candidate Name:** Adarsh Patel | **Institution & Roll:** VIT Bhopal University | 23BAI10486  
**GitHub Repository Link:** https://github.com/adarsh438/yubi-challenge-23bai10486 | **Target Commit Hash:** 9f89f4766ed2cdb93e3e5a4f04cc8cb0f6f0eeed  

### 1. Problem Definition
Institutional bond desks require an engine that eliminates IEEE-754 floating-point drift on cash flows while pricing 100k+ bonds deterministically. The scope covers market conventions (six day-counts, stubs, EOM, India/NSE holiday rolls, amortizing/callable/putable schedules), safeguarded YTM/YTC/YTW/Z-spread solvers, zero-curve interpolation, order-book demand elasticity optimization, and high-throughput batch evaluation.

### 2. Solution Approach with Use Case
**Primary Issuance & Mark-to-Market Flow:**
1. Validate JSON/CSV term sheets into immutable `Decimal` models (`BondTermSheet`); malformed inputs raise typed `BondEngineError`s.
2. Compile coupons, stubs, amortizing balances, and India/NSE rolls via LRU-cached `ScheduleCache`.
3. Price bonds, accrued interest (including ex-coupon), analytical/FD risk sensitivities, YTW, or curve Z-spread in pure `Decimal(prec=50)`.
4. Fit Logit demand to order-book bids to locate the revenue-maximizing issue price $P^*$.
5. Run 100k+ portfolio batches through the isolated NumPy fast path with SHA-256 checksums.

**Trade-Off Rationale:** Separating pure `Decimal(prec=50)` cash-flow math from an isolated `float64` vectorized fast path ensures legal auditability alongside vectorized speed.

### 3. User Interface Design
- **CLI (`python -m bond_engine`):** `demo`, `price`, `batch`, `elasticity`, `bench`, and `serve`.
- **FastAPI (`src/bond_engine/api/app.py`):** `/price`, `/batch`, `/elasticity`, and `/health` with Pydantic v2 Decimal parsing and HTTP 422 errors.
- **Web UI (`GET /`):** Single-page console (zero Node dependencies) for interactive bond pricing, risk KPIs, and elasticity optimization.

### 4. System Architecture & Technical Approach
- **Money Math:** Reference pricing runs inside scoped `localcontext(prec=50, rounding=ROUND_HALF_EVEN)`:
  $$P_{\text{dirty}}(y)=\sum_{k=1}^N CF_k(1+y/m)^{-p_k},\quad D_{\text{Mod}}=\frac{1}{1+y/m}\frac{\sum t_k PV_k}{P_{\text{dirty}}}$$
  with period exponents $p_k$ ($m=1, t_k=\text{DCF}$ for zero-coupons).
- **Solvers:** Safeguarded Newton-Raphson using analytic $P'(y)<0$ and dynamic brackets around $(-m,+\infty)$, falling back to bisection inside `(lo, hi)`.
- **Curves:** `YieldCurve` supports `LINEAR`, `LOG_LINEAR` ($\ln DF(t)$, positive under negative rates), and natural `CUBIC` spline (Thomas tridiagonal solver in `Decimal`).
- **Elasticity:** Logit $Q(P)=M/(1+e^{\alpha+\beta P})$ fitted by deterministic golden-section headroom search + OLS; interior revenue optimum solves $|\varepsilon(P^*)|=\beta P^*(1-s(P^*))=1$.
- **Fast Path:** `GeometryBatchCache` caches unit-notional templates per unique structure and packs length-bucketed `float64` NumPy kernels (`vectorized.py`).

### 5. Invariants, Concurrency & Edge Conditions
87 `pytest` + `hypothesis` tests enforce:
- Par bond (`coupon == YTM => clean_price_pct == 100` on coupon dates); zero-coupon `face/(1+y)^t`; exact `Decimal` `sum(PV_k) == dirty_price`; strict monotonicity in yield.
- `price -> YTM -> price` round-trip `<1e-10` (observed `~1e-13`–`1e-28`); analytical vs finite-difference duration/convexity parity.
- Fast-path parity (`<=1e-10*face`), 5-run SHA-256 determinism, thread-safe `RLock` caches, and normal elasticity $|\varepsilon(P^*)|=1$.
- Edge cases: Feb 29 leap years, EOM 28/29/30/31, NSE holidays (`2025-08-15`, Diwali), ex-coupon negative accrual, 1-day/100-year maturities, negative/180% yields, stubs, duplicate/unsorted/humped curves, and published ISDA 2006 / ICMA Rule 251 vectors.

### 6. Empirical Benchmarks & Performance Metrics
**Environment:** Python 3.13.5, NumPy 2.5.5, Intel64 Family 6 Model 154 Stepping 3 (12 logical cores), 15.73 GB RAM.  
**Assumptions:** Seeded (`seed=42`), 200 templates (6Y–25Y tenor, `ACT/ACT_ICMA`, `30/360_US`, `ACT/365F`, `WEEKEND` & `INDIA_NSE`).

| N | Single-Thread Decimal (b/s, p50) | Cached Vectorized (b/s, p50/p95/p99) | Compiled Kernel (b/s) |
|---:|---|---|---|
| 1k | 474.0 (1531.9us) | 72,946.4 (13.7/14.4/14.5us) | 914,578.4 |
| 10k | 293.4* (2591.7us) | 119,276.4 (8.4/9.3/9.5us) | 76,661.5 |
| 100k | 119.3* (2723.2us) | 99,876.6 (10.0/27.2/29.7us) | 518,942.7 |

*\*Estimated from 1k sample.* `cProfile` (`N=2k`) dropped from 3.34M calls / 16.50s (uncached Decimal) to 14.98k calls / 0.041s (402x speedup).

### 7. Trade-Off Analysis & Scalability Limits
- **Trade-Offs:** `Decimal(prec=50)` sacrifices single-bond speed for exact cash-flow auditability; `GeometryBatchCache` trades ~32k-entry RAM for template vectorization.
- **10x Bottlenecks (1M+ bonds):** Python dict grouping/`np.fromiter` unpacking in `price_batch_fast` and GIL saturation in `/batch`.
- **Remediation:** Pre-pack columnar Arrow/Parquet tensors and shard deterministic chunks across multi-process workers.

### 8. AI Assistance Audit Log
- **Tools Used:** Antigravity AI assistant, `pytest`, `hypothesis`, `numpy`, `fastapi`, `cProfile`.
- **Flawed AI Logic Fixed:**
  1. Initial `_act_act_icma` used `ref_start <= start and end <= ref_end`, misclassifying an 18-month ISDA long stub (`2023-02-01..2024-08-01`) as `1.0` instead of `1+182/366`; fixed with explicit `add_months` regularity verification.
  2. Initial `discount_cash_flows` ran 50-digit `Decimal ** Decimal` per period (`95%` CPU hotspot); switching unit steps to `prev_df * inv_base` cut test runtime nearly 2x.
  3. AST parity guard caught an inline NumPy import leaked into `api/app.py`, resolved via `solve_batch_ytm_fast`.
