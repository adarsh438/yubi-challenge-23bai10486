# High-Precision Bond Pricing Engine (`yubi-challenge-`)

Deterministic, high-throughput fixed-income pricing, risk, curve discounting, and demand elasticity engine built for the **Yubi Engineering Campus Challenge (Problem 1)**.

## Quick Start (One-Command Execution)

```bash
make run
```

Or inside a clean reproducible Docker container (Python 3.12.8, pinned dependencies):

```bash
docker build -t yubi-bond-engine .
docker run --rm yubi-bond-engine
```

`make run` executes the full test & invariant suite (`pytest`) followed by the end-to-end sample evaluation pipeline (`python -m bond_engine demo`) covering sample term sheets, India/NSE holiday rolls, zero-curve Z-spread, order-book demand elasticity (`|e(P*)| = 1`), and 100k vectorized batch pricing in under 30 seconds.

## Architecture Flow

```
  TermSheet (Decimal, Conventions, Stubs, India/NSE Calendar, Amort/Call/Put)
        │
        ├──▶ [1] Schedule & Day-Count Layer (LRU ScheduleCache)
        │         30/360 US, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA & ICMA
        │
        ├──▶ [2] Pure Decimal(prec=50) Reference Path
        │         ├── Pricing: Clean/Dirty/Accrued/Ex-Coupon (exact PV sum)
        │         ├── Solvers: Safeguarded Newton + Bisection (YTM, YTC, YTP, YTW)
        │         ├── Risk: Analytical + Finite-Difference Duration, Convexity, DV01
        │         └── Curve: CSV/JSON Linear, Log-Linear, Cubic Spline + Z-Spread
        │
        ├──▶ [3] Isolated Vectorized Fast Path (src/bond_engine/fast_path/vectorized.py)
        │         GeometryBatchCache ──▶ Length-Bucketed float64 Tensor Kernels (NumPy)
        │         Deterministic index ordering + bit-for-bit identical SHA-256 outputs
        │
        └──▶ [4] Demand Elasticity & Interfaces
                  ├── Logit / Semi-Log / Linear / Constant-Elasticity Optimizer
                  └── CLI (`bond-engine`) + FastAPI (`/price`, `/batch`, `/elasticity`) + UI
```

## Makefile Targets

| Target | Command | Description |
|---|---|---|
| `make run` | `pytest -q` + `python -m bond_engine demo` | End-to-end tests + full sample evaluation (<3 min) |
| `make test` | `pytest -v` | Full unit, edge-case, ISDA/ICMA vector, invariant, parity, determinism & Hypothesis fuzz suite |
| `make bench` | `python -m bond_engine bench` | 1k / 10k / 100k latency (`p50/p95/p99`), throughput & `cProfile` bottleneck report |
| `make serve` | `python -m bond_engine serve` | Start FastAPI server & interactive minimal UI at `http://localhost:8000` |

