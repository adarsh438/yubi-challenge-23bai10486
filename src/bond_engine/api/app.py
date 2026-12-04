"""FastAPI application exposing /price, /batch, /elasticity, /health, and minimal web UI."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from bond_engine.api.schemas import (
    BatchRequest,
    ElasticityRequest,
    PriceRequest,
    YieldCurveIn,
)
from bond_engine.api.ui import UI_HTML
from bond_engine.calendar import list_calendars
from bond_engine.curve import CurvePoint, YieldCurve, parse_tenor_years, price_on_curve, solve_z_spread
from bond_engine.elasticity import OrderBookPoint, analyze_demand
from bond_engine.errors import BondEngineError
from bond_engine.fast_path import DEFAULT_BATCH_CACHE, price_batch_fast, solve_batch_ytm_fast
from bond_engine.pricing import (
    compute_risk,
    price_bond,
    price_from_market_price,
)

app = FastAPI(
    title="Yubi High-Precision Bond Pricing Engine",
    version="0.1.0",
    description="Deterministic Decimal & vectorized fixed-income pricing, risk, curve, and elasticity API.",
)


@app.exception_handler(BondEngineError)
async def _domain_error_handler(_: Request, exc: BondEngineError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": exc.code, "message": exc.message, "details": exc.details},
    )


def _dec_str(val: Decimal | None, places: int = 10) -> str | None:
    if val is None:
        return None
    return f"{val:.{places}f}" if abs(val) < Decimal("1e20") else str(val)


def _curve_from_in(curve_in: YieldCurveIn) -> YieldCurve:
    pts = [
        CurvePoint(
            tenor_years=parse_tenor_years(p.tenor, as_of_date=curve_in.as_of_date),
            rate=p.rate,
        )
        for p in curve_in.points
    ]
    return YieldCurve(
        pts,
        interpolation=curve_in.interpolation,
        compounding=curve_in.compounding,
        as_of_date=curve_in.as_of_date,
    )


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "0.1.0",
        "calendars": list_calendars(),
    }


@app.post("/price")
def price_endpoint(req: PriceRequest) -> dict[str, Any]:
    bond = req.bond.to_domain()

    if req.yield_curve is not None:
        curve = _curve_from_in(req.yield_curve)
        if req.market_price is not None and req.z_spread is None:
            z = solve_z_spread(bond, req.settlement_date, curve, req.market_price, price_type=req.price_type)
        else:
            z = req.z_spread if req.z_spread is not None else Decimal("0")
        c_res = price_on_curve(bond, req.settlement_date, curve, z_spread=z)
        implied = price_from_market_price(bond, req.settlement_date, c_res.clean_price, price_type="clean")
        risk = compute_risk(bond, req.settlement_date, implied.ytm, method="analytical")
        return {
            "mode": "curve",
            "bond_id": bond.bond_id,
            "settlement_date": req.settlement_date.isoformat(),
            "z_spread": str(c_res.z_spread),
            "implied_ytm": str(implied.ytm),
            "clean_price": str(c_res.clean_price),
            "dirty_price": str(c_res.dirty_price),
            "accrued_interest": str(c_res.accrued_interest),
            "clean_price_pct": str(c_res.clean_price * Decimal("100") / bond.face_value),
            "pv_sum_check": str(c_res.pv_sum_check),
            "risk": {
                "macaulay_duration": str(risk.macaulay_duration),
                "modified_duration": str(risk.modified_duration),
                "convexity": str(risk.convexity),
                "dv01": str(risk.dv01),
            },
        }

    if req.market_price is not None:
        res = price_from_market_price(bond, req.settlement_date, req.market_price, price_type=req.price_type)
    elif req.ytm is not None:
        res = price_bond(bond, req.settlement_date, req.ytm, include_option_yields=True)
    else:
        raise BondEngineError("Provide either 'ytm', 'market_price', or 'yield_curve'", code="ValidationError")

    ana = compute_risk(bond, req.settlement_date, res.ytm, method="analytical")
    fd = compute_risk(bond, req.settlement_date, res.ytm, method="finite_diff")
    return {
        "mode": "decimal_reference",
        "bond_id": res.bond_id,
        "settlement_date": res.settlement_date.isoformat(),
        "ytm": str(res.ytm),
        "clean_price": str(res.clean_price),
        "dirty_price": str(res.dirty_price),
        "accrued_interest": str(res.accrued_interest),
        "clean_price_pct": str(res.clean_price_pct),
        "dirty_price_pct": str(res.dirty_price_pct),
        "is_ex_coupon": res.is_ex_coupon,
        "pv_sum_check": str(res.pv_sum_check),
        "ytc": str(res.ytc) if res.ytc is not None else None,
        "ytc_worst_date": res.ytc_worst_date.isoformat() if res.ytc_worst_date else None,
        "ytp": str(res.ytp) if res.ytp is not None else None,
        "ytw": str(res.ytw) if res.ytw is not None else None,
        "risk": {
            "macaulay_duration": str(ana.macaulay_duration),
            "modified_duration": str(ana.modified_duration),
            "convexity": str(ana.convexity),
            "dv01": str(ana.dv01),
            "fd_modified_duration": str(fd.modified_duration),
            "fd_convexity": str(fd.convexity),
        },
        "cash_flows": [
            {
                "period_index": cf.period_index,
                "accrual_start": cf.accrual_start.isoformat(),
                "accrual_end": cf.accrual_end.isoformat(),
                "payment_date": cf.payment_date.isoformat(),
                "year_fraction": str(cf.year_fraction),
                "outstanding_principal": str(cf.outstanding_principal),
                "coupon_amount": str(cf.coupon_amount),
                "principal_amount": str(cf.principal_amount),
                "total_amount": str(cf.total_amount),
                "is_stub": cf.is_stub,
            }
            for cf in res.cash_flows
        ],
    }


@app.post("/batch")
def batch_endpoint(req: BatchRequest) -> dict[str, Any]:
    if not req.items:
        return {"count": 0, "mode": req.mode, "results": [], "sha256": hashlib.sha256(b"").hexdigest()}

    bonds = [item.bond.to_domain() for item in req.items]
    settle_dates = [item.settlement_date or req.settlement_date for item in req.items]
    has_ytm = [item.ytm is not None for item in req.items]
    has_px = [item.market_price is not None for item in req.items]

    if req.mode == "fast" and all(has_ytm):
        ytms = [item.ytm for item in req.items]
        fast_res = price_batch_fast(bonds, settle_dates, ytms, cache=DEFAULT_BATCH_CACHE)  # type: ignore[arg-type]
        results = [
            {
                "bond_id": b.bond_id,
                "ytm": float(fast_res.ytm[i]),
                "clean_price": float(fast_res.clean_price[i]),
                "dirty_price": float(fast_res.dirty_price[i]),
                "accrued_interest": float(fast_res.accrued_interest[i]),
                "clean_price_pct": float(fast_res.clean_price_pct[i]),
                "macaulay_duration": float(fast_res.macaulay_duration[i]),
                "modified_duration": float(fast_res.modified_duration[i]),
                "convexity": float(fast_res.convexity[i]),
                "dv01": float(fast_res.dv01[i]),
            }
            for i, b in enumerate(bonds)
        ]
        digest = hashlib.sha256(fast_res.checksum_bytes()).hexdigest()
        return {"count": len(results), "mode": "fast", "sha256": digest, "results": results}

    if req.mode == "fast" and all(has_px):
        pxs = [item.market_price for item in req.items]
        solved = solve_batch_ytm_fast(
            bonds, settle_dates, pxs, price_type=req.price_type, cache=DEFAULT_BATCH_CACHE  # type: ignore[arg-type]
        )
        results = [
            {
                "bond_id": b.bond_id,
                "ytm": float(solved.ytm[i]),
                "clean_price": float(solved.clean_price[i]),
                "dirty_price": float(solved.dirty_price[i]),
                "accrued_interest": float(solved.accrued_interest[i]),
                "clean_price_pct": float(solved.clean_price_pct[i]),
                "macaulay_duration": float(solved.macaulay_duration[i]),
                "modified_duration": float(solved.modified_duration[i]),
                "convexity": float(solved.convexity[i]),
                "dv01": float(solved.dv01[i]),
            }
            for i, b in enumerate(bonds)
        ]
        digest = hashlib.sha256(solved.checksum_bytes()).hexdigest()
        return {"count": len(results), "mode": "fast", "sha256": digest, "results": results}

    # Reference Decimal path (also handles mixed ytm / market_price items)
    results_ref: list[dict[str, Any]] = []
    hasher = hashlib.sha256()
    for b, s_dt, item in zip(bonds, settle_dates, req.items):
        if item.market_price is not None:
            pr = price_from_market_price(b, s_dt, item.market_price, price_type=req.price_type)
        elif item.ytm is not None:
            pr = price_bond(b, s_dt, item.ytm, include_option_yields=True)
        else:
            raise BondEngineError(
                f"Batch item {b.bond_id!r} requires either ytm or market_price", code="ValidationError"
            )
        rk = compute_risk(b, s_dt, pr.ytm, method="analytical")
        row = {
            "bond_id": pr.bond_id,
            "ytm": str(pr.ytm),
            "clean_price": str(pr.clean_price),
            "dirty_price": str(pr.dirty_price),
            "accrued_interest": str(pr.accrued_interest),
            "clean_price_pct": str(pr.clean_price_pct),
            "macaulay_duration": str(rk.macaulay_duration),
            "modified_duration": str(rk.modified_duration),
            "convexity": str(rk.convexity),
            "dv01": str(rk.dv01),
            "ytw": str(pr.ytw) if pr.ytw is not None else None,
        }
        hasher.update(f"{row['bond_id']}|{row['clean_price']}|{row['ytm']};".encode("utf-8"))
        results_ref.append(row)

    return {"count": len(results_ref), "mode": "reference", "sha256": hasher.hexdigest(), "results": results_ref}


@app.post("/elasticity")
def elasticity_endpoint(req: ElasticityRequest) -> dict[str, Any]:
    points = [
        OrderBookPoint(quantity=pt.quantity, price=pt.price, ytm=pt.ytm)
        for pt in req.order_book
    ]
    domain_bond = req.bond.to_domain() if req.bond is not None else None
    res = analyze_demand(
        points,
        target_price=req.target_price,
        model_type=req.model_type,
        term_sheet=domain_bond,
        settlement_date=req.settlement_date,
        market_size=req.market_size,
        grid_points=req.grid_points,
    )
    return {
        "model_type": res.model_type.value,
        "parameters": {k: str(v) for k, v in res.parameters.items()},
        "r_squared": str(res.r_squared),
        "rmse": str(res.rmse),
        "target_price": str(res.target_price),
        "predicted_demand": str(res.predicted_demand),
        "expected_revenue": str(res.expected_revenue),
        "price_elasticity": str(res.price_elasticity),
        "yield_elasticity": str(res.yield_elasticity) if res.yield_elasticity is not None else None,
        "optimal_price": str(res.optimal_price),
        "optimal_ytm": str(res.optimal_ytm) if res.optimal_ytm is not None else None,
        "optimal_demand": str(res.optimal_demand),
        "max_revenue": str(res.max_revenue),
        "elasticity_at_optimal": str(res.elasticity_at_optimal),
        "has_interior_optimum": res.has_interior_optimum,
        "assumptions": list(res.assumptions),
        "sensitivity_table": [
            {
                "price": str(r.price),
                "ytm": str(r.ytm) if r.ytm is not None else None,
                "demand": str(r.demand),
                "revenue": str(r.revenue),
                "elasticity": str(r.elasticity),
                "marginal_revenue": str(r.marginal_revenue),
                "is_optimal": r.is_optimal,
            }
            for r in res.sensitivity_table
        ],
    }


@app.get("/", response_class=HTMLResponse)
def minimal_ui() -> HTMLResponse:
    return HTMLResponse(content=UI_HTML)
