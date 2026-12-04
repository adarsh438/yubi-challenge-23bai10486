"""Command-line interface for the High-Precision Bond Pricing Engine."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from bond_engine.api.schemas import BondTermSheetIn
from bond_engine.benchmarks import (
    format_benchmark_report,
    generate_benchmark_portfolio,
    run_benchmark_suite,
)
from bond_engine.curve import YieldCurve, price_on_curve, solve_z_spread
from bond_engine.elasticity import (
    DemandModelType,
    analyze_demand,
    load_order_book_csv,
    load_order_book_json,
)
from bond_engine.fast_path import GeometryBatchCache, price_batch_fast
from bond_engine.models import InterpolationMethod
from bond_engine.pricing import compute_risk, price_bond, price_from_market_price
from bond_engine.schedule import ScheduleCache


def _default_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "data"


def _load_bonds_payload(path: Path) -> tuple[date, list[tuple[Any, Decimal]]]:
    payload = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    settle = date.fromisoformat(payload["settlement_date"])
    out = []
    for item in payload["bonds"]:
        ytm_raw = item.get("ytm")
        bond_data = {k: v for k, v in item.items() if k != "ytm"}
        bond = BondTermSheetIn.model_validate(bond_data).to_domain()
        ytm = Decimal(str(ytm_raw)) if ytm_raw is not None else Decimal("0.07")
        out.append((bond, ytm))
    return settle, out


def cmd_demo(args: argparse.Namespace) -> int:
    t_start = time.perf_counter()
    data_dir = Path(args.data_dir) if args.data_dir else _default_data_dir()

    print("=== 1. Sample Portfolio Reference Decimal Pricing, Risk & Option Yields ===")
    settle, items = _load_bonds_payload(data_dir / "sample_bonds.json")
    for bond, ytm in items:
        res = price_bond(bond, settle, ytm, include_option_yields=True)
        ana = compute_risk(bond, settle, ytm, method="analytical")
        fd = compute_risk(bond, settle, ytm, method="finite_diff")
        rt = price_from_market_price(bond, settle, res.clean_price, price_type="clean")
        rt_err = abs(rt.ytm - ytm)
        ytw_str = f"{res.ytw:.6f}" if res.ytw is not None else "n/a"
        print(
            f"  {bond.bond_id:<18} | Clean={res.clean_price:10.4f} | Dirty={res.dirty_price:10.4f} | "
            f"AI={res.accrued_interest:8.4f} | ModDur={ana.modified_duration:6.4f} "
            f"(FD diff={abs(ana.modified_duration - fd.modified_duration):.2e}) | "
            f"YTW={ytw_str} | RT_err={rt_err:.2e}"
        )

    print("\n=== 2. Yield Curve Discounting & Z-Spread (CSV + JSON) ===")
    curve_csv = YieldCurve.from_csv(data_dir / "sample_curve.csv", interpolation=InterpolationMethod.LOG_LINEAR)
    curve_json = YieldCurve.from_json(data_dir / "sample_curve.json")
    gsec, _ = items[0]
    c_res = price_on_curve(gsec, settle, curve_json, z_spread=Decimal("0.0045"))
    solved_z = solve_z_spread(gsec, settle, curve_json, c_res.clean_price, price_type="clean")
    print(
        f"  Curve CSV 5Y DF (LOG_LINEAR)={curve_csv.discount_factor('5'):.8f} | "
        f"Curve JSON (CUBIC) Clean={c_res.clean_price:.4f} | Z-spread round-trip err={abs(solved_z - Decimal('0.0045')):.2e}"
    )

    print("\n=== 3. Price Elasticity of Demand & Optimal Revenue ===")
    ob = load_order_book_csv(data_dir / "sample_orderbook.csv")
    el = analyze_demand(
        ob,
        target_price=Decimal("100"),
        model_type=DemandModelType.LOGIT,
        term_sheet=items[1][0],
        settlement_date=settle,
    )
    print(
        f"  Model=LOGIT | R^2={el.r_squared:.6f} | e(100)={el.price_elasticity:.4f} | "
        f"P*={el.optimal_price:.4f} (YTM*={el.optimal_ytm:.6f}) | "
        f"|e(P*)|={abs(el.elasticity_at_optimal):.12f} | MaxRev={el.max_revenue:.2f}"
    )

    print("\n=== 4. High-Throughput 100k Deterministic Batch + Parity Check ===")
    b100, s100, y100 = generate_benchmark_portfolio(100_000, seed=42, n_templates=200)
    gcache = GeometryBatchCache(maxsize=32768)
    scache = ScheduleCache(maxsize=4096)
    _ = price_batch_fast(b100, s100, y100, cache=gcache, schedule_cache=scache)  # warm cache
    t0 = time.perf_counter()
    r_run1 = price_batch_fast(b100, s100, y100, cache=gcache, schedule_cache=scache)
    dt_batch = time.perf_counter() - t0
    r_run2 = price_batch_fast(b100, s100, y100, cache=gcache, schedule_cache=scache)
    h1 = hashlib.sha256(r_run1.checksum_bytes()).hexdigest()
    h2 = hashlib.sha256(r_run2.checksum_bytes()).hexdigest()
    ref_sample = price_bond(b100[0], s100, y100[0], include_option_yields=False)
    parity_err = abs(r_run1.clean_price[0] - float(ref_sample.clean_price))
    print(
        f"  100,000 bonds priced in {dt_batch:.4f}s ({100_000 / dt_batch:,.1f} bonds/sec) | "
        f"Parity err[0]={parity_err:.2e} | SHA256 identical={h1 == h2} ({h1[:16]}...)"
    )
    print(f"\nDemo completed end-to-end in {time.perf_counter() - t_start:.2f}s.")
    return 0


def cmd_price(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"), parse_float=Decimal)
    bond = BondTermSheetIn.model_validate(payload["bond"]).to_domain()
    settle = date.fromisoformat(payload["settlement_date"])
    if "market_price" in payload and payload["market_price"] is not None:
        res = price_from_market_price(
            bond, settle, payload["market_price"], price_type=payload.get("price_type", "clean")
        )
    else:
        res = price_bond(bond, settle, payload["ytm"], include_option_yields=True)
    risk = compute_risk(bond, settle, res.ytm, method="analytical")
    out = {
        "bond_id": res.bond_id,
        "ytm": str(res.ytm),
        "clean_price": str(res.clean_price),
        "dirty_price": str(res.dirty_price),
        "accrued_interest": str(res.accrued_interest),
        "ytw": str(res.ytw) if res.ytw is not None else None,
        "modified_duration": str(risk.modified_duration),
        "convexity": str(risk.convexity),
        "dv01": str(risk.dv01),
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    settle, items = _load_bonds_payload(Path(args.input))
    bonds = [b for b, _ in items]
    ytms = [y for _, y in items]
    if args.mode == "fast":
        res = price_batch_fast(bonds, settle, ytms)
        rows = [
            {
                "bond_id": b.bond_id,
                "ytm": float(res.ytm[i]),
                "clean_price": float(res.clean_price[i]),
                "dirty_price": float(res.dirty_price[i]),
                "modified_duration": float(res.modified_duration[i]),
            }
            for i, b in enumerate(bonds)
        ]
        print(json.dumps({"mode": "fast", "count": len(rows), "results": rows}, indent=2))
    else:
        rows_ref = []
        for b, y in items:
            pr = price_bond(b, settle, y)
            rk = compute_risk(b, settle, y)
            rows_ref.append(
                {
                    "bond_id": pr.bond_id,
                    "ytm": str(pr.ytm),
                    "clean_price": str(pr.clean_price),
                    "dirty_price": str(pr.dirty_price),
                    "modified_duration": str(rk.modified_duration),
                }
            )
        print(json.dumps({"mode": "reference", "count": len(rows_ref), "results": rows_ref}, indent=2))
    return 0


def cmd_elasticity(args: argparse.Namespace) -> int:
    path = Path(args.input)
    book = load_order_book_json(path) if path.suffix.lower() == ".json" else load_order_book_csv(path)
    res = analyze_demand(
        book,
        target_price=Decimal(args.target_price) if args.target_price else None,
        model_type=DemandModelType(args.model),
    )
    out = {
        "model_type": res.model_type.value,
        "r_squared": str(res.r_squared),
        "price_elasticity": str(res.price_elasticity),
        "optimal_price": str(res.optimal_price),
        "max_revenue": str(res.max_revenue),
        "elasticity_at_optimal": str(res.elasticity_at_optimal),
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_bench(_: argparse.Namespace) -> int:
    report = run_benchmark_suite()
    print(format_benchmark_report(report))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("bond_engine.api.app:app", host=args.host, port=args.port, reload=False)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bond-engine", description="Yubi High-Precision Bond Pricing Engine CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Run end-to-end sample evaluation demo")
    p_demo.add_argument("--data-dir", default=None)
    p_demo.set_defaults(func=cmd_demo)

    p_price = sub.add_parser("price", help="Price a single bond from JSON")
    p_price.add_argument("--input", required=True)
    p_price.set_defaults(func=cmd_price)

    p_batch = sub.add_parser("batch", help="Batch price portfolio JSON")
    p_batch.add_argument("--input", required=True)
    p_batch.add_argument("--mode", choices=["fast", "reference"], default="fast")
    p_batch.set_defaults(func=cmd_batch)

    p_el = sub.add_parser("elasticity", help="Fit demand elasticity and optimize proceeds")
    p_el.add_argument("--input", required=True)
    p_el.add_argument("--model", default="LOGIT", choices=[m.value for m in DemandModelType])
    p_el.add_argument("--target-price", default=None)
    p_el.set_defaults(func=cmd_elasticity)

    p_bench = sub.add_parser("bench", help="Run 1k/10k/100k latency and throughput benchmarks")
    p_bench.set_defaults(func=cmd_bench)

    p_serve = sub.add_parser("serve", help="Start FastAPI service")
    p_serve.add_argument("--host", default="0.0.0.0")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
