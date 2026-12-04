"""Deterministic benchmarking and cProfile bottleneck analysis for 1k, 10k, and 100k bonds."""

from __future__ import annotations

import cProfile
import ctypes
import io
import os
import platform
import pstats
import random
import time
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import numpy as np

from bond_engine.calendar import BusinessDayConvention
from bond_engine.fast_path.vectorized import (
    GeometryBatchCache,
    price_batch_fast,
    price_compiled_tensors,
)
from bond_engine.models import BondTermSheet, DayCountConvention, Frequency
from bond_engine.pricing.decimal_pricer import price_bond
from bond_engine.pricing.risk import compute_risk
from bond_engine.schedule.cache import ScheduleCache


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    n_bonds: int
    mode: str
    total_seconds: float
    throughput_bonds_per_sec: float
    p50_us_per_bond: float
    p95_us_per_bond: float
    p99_us_per_bond: float


def _system_ram_gb() -> float:
    if os.name == "nt":
        class _MemoryStatusEx(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        mem = _MemoryStatusEx()
        mem.dwLength = ctypes.sizeof(_MemoryStatusEx)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
        return round(mem.ullTotalPhys / (1024**3), 2)
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024**2), 2)
    except OSError:
        pass
    return 0.0


def collect_environment_info() -> dict[str, Any]:
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "cpu_cores_logical": os.cpu_count() or 1,
        "ram_gb": _system_ram_gb(),
        "numpy_version": np.__version__,
    }


def generate_benchmark_portfolio(
    n_bonds: int,
    *,
    seed: int = 42,
    n_templates: int = 200,
) -> tuple[list[BondTermSheet], date, list[Decimal]]:
    """Generate a deterministic, seeded portfolio of `n_bonds` across `n_templates` structures."""
    rng = random.Random(seed)
    settle = date(2025, 4, 15)
    freqs = [Frequency.SEMI_ANNUAL, Frequency.ANNUAL, Frequency.QUARTERLY]
    dccs = [DayCountConvention.ACT_ACT_ICMA, DayCountConvention.THIRTY_360_US, DayCountConvention.ACT_365F]
    cals = ["WEEKEND", "INDIA_NSE"]

    templates: list[tuple[date, date, Frequency, DayCountConvention, str]] = []
    for i in range(n_templates):
        issue_dt = date(2020, 1, 15) + timedelta(days=(i % 12) * 30)
        mat_years = 6 + (i % 20)  # maturities 2026-2046, strictly after settle 2025-04-15
        mat_dt = date(issue_dt.year + mat_years, issue_dt.month, min(28, issue_dt.day))
        templates.append(
            (
                issue_dt,
                mat_dt,
                freqs[i % len(freqs)],
                dccs[i % len(dccs)],
                cals[i % len(cals)],
            )
        )

    bonds: list[BondTermSheet] = []
    ytms: list[Decimal] = []
    for i in range(n_bonds):
        issue_dt, mat_dt, freq, dcc, cal = templates[i % n_templates]
        cpn = Decimal(rng.randint(450, 950)) / Decimal("10000")
        ytm = Decimal(rng.randint(400, 1000)) / Decimal("10000")
        face = Decimal(rng.choice(["100", "1000", "10000"]))
        bonds.append(
            BondTermSheet(
                bond_id=f"BENCH_{i:06d}",
                face_value=face,
                coupon_rate=cpn,
                frequency=freq,
                issue_date=issue_dt,
                maturity_date=mat_dt,
                day_count=dcc,
                business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
                calendar_id=cal,
            )
        )
        ytms.append(ytm)
    return bonds, settle, ytms


def _bench_reference_single_thread(
    bonds: list[BondTermSheet],
    settle: date,
    ytms: list[Decimal],
    *,
    max_exact_n: int = 1000,
) -> BenchmarkRow:
    """Measure single-thread pure Decimal reference pricing + risk."""
    n = len(bonds)
    sample_n = min(n, max_exact_n)
    sched_cache = ScheduleCache(maxsize=4096)
    per_bond_us: list[float] = []

    t0 = time.perf_counter()
    for i in range(sample_n):
        b0 = time.perf_counter_ns()
        _ = price_bond(bonds[i], settle, ytms[i], cache=sched_cache, include_option_yields=False)
        _ = compute_risk(bonds[i], settle, ytms[i], method="analytical", cache=sched_cache)
        b1 = time.perf_counter_ns()
        per_bond_us.append((b1 - b0) / 1000.0)
    elapsed_sample = time.perf_counter() - t0

    throughput = sample_n / elapsed_sample
    est_total = n / throughput
    arr = np.array(per_bond_us, dtype=np.float64)
    return BenchmarkRow(
        n_bonds=n,
        mode="single_thread_decimal" if sample_n == n else f"single_thread_decimal_est({sample_n})",
        total_seconds=est_total,
        throughput_bonds_per_sec=throughput,
        p50_us_per_bond=float(np.percentile(arr, 50)),
        p95_us_per_bond=float(np.percentile(arr, 95)),
        p99_us_per_bond=float(np.percentile(arr, 99)),
    )


def _bench_vectorized_end_to_end(
    bonds: list[BondTermSheet],
    settle: date,
    ytms: list[Decimal],
    *,
    trials: int = 5,
) -> BenchmarkRow:
    """Measure end-to-end vectorized fast path (with warm geometry cache) across trials."""
    n = len(bonds)
    geom_cache = GeometryBatchCache(maxsize=32768)
    sched_cache = ScheduleCache(maxsize=4096)
    # Warm cache once (measures steady-state cached-schedule batch serving)
    _ = price_batch_fast(bonds, settle, ytms, cache=geom_cache, schedule_cache=sched_cache)

    trial_us_per_bond: list[float] = []
    trial_secs: list[float] = []
    for _ in range(trials):
        t0 = time.perf_counter_ns()
        _ = price_batch_fast(bonds, settle, ytms, cache=geom_cache, schedule_cache=sched_cache)
        dt_ns = time.perf_counter_ns() - t0
        trial_secs.append(dt_ns / 1e9)
        trial_us_per_bond.append((dt_ns / 1000.0) / n)

    median_sec = float(np.median(trial_secs))
    arr = np.array(trial_us_per_bond, dtype=np.float64)
    return BenchmarkRow(
        n_bonds=n,
        mode="vectorized_cached_fast_path",
        total_seconds=median_sec,
        throughput_bonds_per_sec=n / median_sec,
        p50_us_per_bond=float(np.percentile(arr, 50)),
        p95_us_per_bond=float(np.percentile(arr, 95)),
        p99_us_per_bond=float(np.percentile(arr, 99)),
    )


def _bench_vectorized_compiled_kernel(n_bonds: int, *, trials: int = 7) -> BenchmarkRow:
    """Measure pure vectorized NumPy pricing+risk kernel on pre-compiled (N, 20) tensors."""
    k = 20
    periods = np.broadcast_to(np.arange(1, k + 1, dtype=np.float64), (n_bonds, k)).copy()
    amounts = np.full((n_bonds, k), 3.5, dtype=np.float64)
    amounts[:, -1] += 100.0
    accrued = np.zeros(n_bonds, dtype=np.float64)
    faces = np.full(n_bonds, 100.0, dtype=np.float64)
    freqs = np.full(n_bonds, 2.0, dtype=np.float64)
    ytms = np.linspace(0.04, 0.09, n_bonds, dtype=np.float64)

    # Warmup
    _ = price_compiled_tensors(periods, amounts, accrued, faces, freqs, ytms)

    trial_us: list[float] = []
    trial_secs: list[float] = []
    for _ in range(trials):
        t0 = time.perf_counter_ns()
        _ = price_compiled_tensors(periods, amounts, accrued, faces, freqs, ytms)
        dt_ns = time.perf_counter_ns() - t0
        trial_secs.append(dt_ns / 1e9)
        trial_us.append((dt_ns / 1000.0) / n_bonds)

    median_sec = float(np.median(trial_secs))
    arr = np.array(trial_us, dtype=np.float64)
    return BenchmarkRow(
        n_bonds=n_bonds,
        mode="vectorized_compiled_kernel",
        total_seconds=median_sec,
        throughput_bonds_per_sec=n_bonds / median_sec,
        p50_us_per_bond=float(np.percentile(arr, 50)),
        p95_us_per_bond=float(np.percentile(arr, 95)),
        p99_us_per_bond=float(np.percentile(arr, 99)),
    )


def profile_bottleneck(n_bonds: int = 2000) -> dict[str, Any]:
    """Run cProfile comparing uncached Decimal reference vs cached vectorized fast path."""
    bonds, settle, ytms = generate_benchmark_portfolio(n_bonds, seed=42, n_templates=200)

    prof_ref = cProfile.Profile()
    uncached = ScheduleCache(maxsize=1)  # effectively uncached per distinct template
    prof_ref.enable()
    for i in range(n_bonds):
        _ = price_bond(bonds[i], settle, ytms[i], cache=uncached, include_option_yields=False)
    prof_ref.disable()

    s_ref = io.StringIO()
    ps_ref = pstats.Stats(prof_ref, stream=s_ref).sort_stats("tottime")
    ps_ref.print_stats(8)

    prof_fast = cProfile.Profile()
    geom_cache = GeometryBatchCache(maxsize=32768)
    sched_cache = ScheduleCache(maxsize=4096)
    _ = price_batch_fast(bonds, settle, ytms, cache=geom_cache, schedule_cache=sched_cache)
    prof_fast.enable()
    _ = price_batch_fast(bonds, settle, ytms, cache=geom_cache, schedule_cache=sched_cache)
    prof_fast.disable()

    s_fast = io.StringIO()
    ps_fast = pstats.Stats(prof_fast, stream=s_fast).sort_stats("tottime")
    ps_fast.print_stats(8)

    return {
        "n_bonds": n_bonds,
        "reference_uncached_profile": s_ref.getvalue(),
        "vectorized_cached_profile": s_fast.getvalue(),
    }


def run_benchmark_suite(sizes: tuple[int, ...] = (1_000, 10_000, 100_000)) -> dict[str, Any]:
    """Execute full 1k, 10k, 100k benchmarks and return structured metrics."""
    env = collect_environment_info()
    rows: list[BenchmarkRow] = []

    for n in sizes:
        bonds, settle, ytms = generate_benchmark_portfolio(n, seed=42, n_templates=200)
        rows.append(_bench_reference_single_thread(bonds, settle, ytms))
        rows.append(_bench_vectorized_end_to_end(bonds, settle, ytms))
        rows.append(_bench_vectorized_compiled_kernel(n))

    profile_info = profile_bottleneck(2000)
    return {
        "environment": env,
        "data_assumptions": (
            "Seeded portfolio (seed=42), 200 distinct bond convention/maturity templates "
            "(6Y-25Y original tenor / 1Y-20Y remaining at 2025-04-15 settle, semi-annual/annual/quarterly, "
            "ACT/ACT_ICMA, 30/360_US, ACT/365F, WEEKEND & INDIA_NSE calendars), randomized coupons/yields/faces."
        ),
        "results": rows,
        "profile": profile_info,
    }


def format_benchmark_report(report: dict[str, Any]) -> str:
    """Format benchmark dictionary as a clean console report."""
    env = report["environment"]
    lines = [
        "=== Yubi Bond Pricing Engine Benchmarks ===",
        f"Python: {env['python_version']} | NumPy: {env['numpy_version']} | CPU: {env['processor']} ({env['cpu_cores_logical']} logical cores) | RAM: {env['ram_gb']} GB",
        f"Assumptions: {report['data_assumptions']}",
        "",
        f"{'N':>8} | {'Mode':<32} | {'Time(s)':>9} | {'Throughput(b/s)':>16} | {'p50(us)':>9} | {'p95(us)':>9} | {'p99(us)':>9}",
        "-" * 106,
    ]
    for r in report["results"]:
        lines.append(
            f"{r.n_bonds:>8,d} | {r.mode:<32} | {r.total_seconds:>9.4f} | {r.throughput_bonds_per_sec:>16,.1f} | "
            f"{r.p50_us_per_bond:>9.2f} | {r.p95_us_per_bond:>9.2f} | {r.p99_us_per_bond:>9.2f}"
        )
    lines.append("")
    lines.append("--- cProfile Top Bottlenecks (Reference Uncached, N=2,000) ---")
    lines.append(report["profile"]["reference_uncached_profile"].strip())
    lines.append("")
    lines.append("--- cProfile Top Bottlenecks (Cached Vectorized Fast Path, N=2,000) ---")
    lines.append(report["profile"]["vectorized_cached_profile"].strip())
    return "\n".join(lines)
