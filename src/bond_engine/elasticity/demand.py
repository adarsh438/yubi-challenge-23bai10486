"""Price elasticity of demand modeling and revenue maximization for bond issues."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from enum import Enum
from pathlib import Path
from typing import Sequence

from bond_engine.errors import ElasticityFitError, ValidationError
from bond_engine.models import BondTermSheet, to_decimal
from bond_engine.pricing.decimal_pricer import price_bond
from bond_engine.pricing.risk import compute_risk
from bond_engine.pricing.solvers import solve_ytm

_PREC = 50


class DemandModelType(str, Enum):
    """Supported demand curve functional forms."""

    LOGIT = "LOGIT"
    SEMI_LOG = "SEMI_LOG"
    LINEAR = "LINEAR"
    CONSTANT_ELASTICITY = "CONSTANT_ELASTICITY"


@dataclass(frozen=True, slots=True)
class OrderBookPoint:
    """Single observed or bid point from a bond order book."""

    quantity: Decimal
    price: Decimal | None = None
    ytm: Decimal | None = None

    def __post_init__(self) -> None:
        try:
            q = to_decimal(self.quantity, field_name="quantity")
        except ValidationError as exc:
            raise ElasticityFitError(exc.message, details=exc.details) from exc
        if q <= Decimal("0"):
            raise ElasticityFitError(f"Order-book quantity must be > 0, got {q}")
        object.__setattr__(self, "quantity", q)

        if self.price is None and self.ytm is None:
            raise ElasticityFitError("OrderBookPoint requires either price or ytm")
        if self.price is not None:
            try:
                p = to_decimal(self.price, field_name="price")
            except ValidationError as exc:
                raise ElasticityFitError(exc.message, details=exc.details) from exc
            if p <= Decimal("0"):
                raise ElasticityFitError(f"Order-book price must be > 0, got {p}")
            object.__setattr__(self, "price", p)
        if self.ytm is not None:
            try:
                y = to_decimal(self.ytm, field_name="ytm")
            except ValidationError as exc:
                raise ElasticityFitError(exc.message, details=exc.details) from exc
            object.__setattr__(self, "ytm", y)


@dataclass(frozen=True, slots=True)
class SensitivityRow:
    """Single row of the price/yield-demand-revenue sensitivity table."""

    price: Decimal
    ytm: Decimal | None
    demand: Decimal
    revenue: Decimal
    elasticity: Decimal
    marginal_revenue: Decimal
    is_optimal: bool = False


@dataclass(frozen=True, slots=True)
class DemandAnalysisResult:
    """Fitted demand curve, elasticity at target price, optimal revenue price, and sensitivity table."""

    model_type: DemandModelType
    parameters: dict[str, Decimal]
    r_squared: Decimal
    rmse: Decimal
    target_price: Decimal
    predicted_demand: Decimal
    expected_revenue: Decimal
    price_elasticity: Decimal
    yield_elasticity: Decimal | None
    optimal_price: Decimal
    optimal_ytm: Decimal | None
    optimal_demand: Decimal
    max_revenue: Decimal
    elasticity_at_optimal: Decimal
    has_interior_optimum: bool
    sensitivity_table: tuple[SensitivityRow, ...]
    assumptions: tuple[str, ...]


def _ols_simple(xs: Sequence[Decimal], ys: Sequence[Decimal]) -> tuple[Decimal, Decimal]:
    """Exact deterministic OLS regression y = intercept + slope * x in Decimal."""
    n = Decimal(len(xs))
    mean_x = sum(xs, Decimal("0")) / n
    mean_y = sum(ys, Decimal("0")) / n
    sxx = sum(((x - mean_x) ** 2 for x in xs), Decimal("0"))
    if sxx == Decimal("0"):
        raise ElasticityFitError("Order-book prices must contain at least two distinct values")
    sxy = sum(((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)), Decimal("0"))
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    return intercept, slope


def _goodness_of_fit(actuals: Sequence[Decimal], preds: Sequence[Decimal]) -> tuple[Decimal, Decimal]:
    n = Decimal(len(actuals))
    mean_q = sum(actuals, Decimal("0")) / n
    sse = sum(((a - p) ** 2 for a, p in zip(actuals, preds)), Decimal("0"))
    sst = sum(((a - mean_q) ** 2 for a in actuals), Decimal("0"))
    rmse = (sse / n).sqrt()
    r2 = Decimal("1") - (sse / sst) if sst > Decimal("0") else Decimal("1")
    return r2, rmse


class FittedDemandModel:
    """Callable demand curve with analytical elasticity and revenue optimization."""

    def __init__(
        self,
        model_type: DemandModelType,
        parameters: dict[str, Decimal],
        *,
        r_squared: Decimal,
        rmse: Decimal,
        price_bounds: tuple[Decimal, Decimal],
    ) -> None:
        self.model_type = model_type
        self.parameters = parameters
        self.r_squared = r_squared
        self.rmse = rmse
        self.price_bounds = price_bounds

    def predict(self, price: Decimal) -> Decimal:
        p = to_decimal(price, field_name="price")
        if p <= Decimal("0"):
            raise ElasticityFitError(f"Price must be > 0, got {p}")
        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN
            if self.model_type == DemandModelType.LOGIT:
                m = self.parameters["market_size"]
                a = self.parameters["alpha"]
                b = self.parameters["beta"]
                z = a + b * p
                if z > Decimal("100"):
                    return Decimal("0")
                if z < Decimal("-100"):
                    return m
                return m / (Decimal("1") + z.exp())
            if self.model_type == DemandModelType.SEMI_LOG:
                a = self.parameters["scale_a"]
                b = self.parameters["beta"]
                return a * (-b * p).exp()
            if self.model_type == DemandModelType.LINEAR:
                a = self.parameters["intercept"]
                b = self.parameters["slope"]
                q = a - b * p
                return q if q > Decimal("0") else Decimal("0")
            if self.model_type == DemandModelType.CONSTANT_ELASTICITY:
                a = self.parameters["scale_a"]
                b = self.parameters["beta"]
                return a * (p ** b)
        raise ElasticityFitError(f"Unsupported demand model: {self.model_type}")

    def elasticity(self, price: Decimal) -> Decimal:
        """Compute point price elasticity of demand e(P) = (P/Q) * dQ/dP."""
        p = to_decimal(price, field_name="price")
        if p <= Decimal("0"):
            raise ElasticityFitError(f"Price must be > 0, got {p}")
        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN
            if self.model_type == DemandModelType.LOGIT:
                a = self.parameters["alpha"]
                b = self.parameters["beta"]
                z = a + b * p
                # 1 - s(P) = exp(z) / (1 + exp(z))
                if z > Decimal("100"):
                    one_minus_s = Decimal("1")
                elif z < Decimal("-100"):
                    one_minus_s = Decimal("0")
                else:
                    ez = z.exp()
                    one_minus_s = ez / (Decimal("1") + ez)
                return -b * p * one_minus_s
            if self.model_type == DemandModelType.SEMI_LOG:
                return -self.parameters["beta"] * p
            if self.model_type == DemandModelType.LINEAR:
                a = self.parameters["intercept"]
                b = self.parameters["slope"]
                q = a - b * p
                if q <= Decimal("0"):
                    raise ElasticityFitError(f"Linear demand vanishes at price {p} (>= {a/b})")
                return -(b * p) / q
            if self.model_type == DemandModelType.CONSTANT_ELASTICITY:
                return self.parameters["beta"]
        raise ElasticityFitError(f"Unsupported demand model: {self.model_type}")

    def revenue_maximizing_price(self) -> tuple[Decimal, bool]:
        """Return (optimal_price, has_interior_optimum) where interior optimum satisfies |e(P*)| = 1."""
        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN

            if self.model_type == DemandModelType.SEMI_LOG:
                return Decimal("1") / self.parameters["beta"], True

            if self.model_type == DemandModelType.LINEAR:
                return self.parameters["intercept"] / (Decimal("2") * self.parameters["slope"]), True

            if self.model_type == DemandModelType.CONSTANT_ELASTICITY:
                b = self.parameters["beta"]
                p_min, p_max = self.price_bounds
                if b == Decimal("-1"):
                    return (p_min + p_max) * Decimal("0.5"), True
                # Monotonic revenue on (0, inf); return constrained observed-band optimum.
                return (p_min if b < Decimal("-1") else p_max), False

            if self.model_type == DemandModelType.LOGIT:
                a = self.parameters["alpha"]
                b = self.parameters["beta"]

                # Solve g(P) = b * P * (1 - s(P)) - 1 = 0, strictly increasing for P > 0.
                def g(p: Decimal) -> tuple[Decimal, Decimal]:
                    z = a + b * p
                    if z > Decimal("100"):
                        one_minus_s = Decimal("1")
                        s = Decimal("0")
                    elif z < Decimal("-100"):
                        one_minus_s = Decimal("0")
                        s = Decimal("1")
                    else:
                        ez = z.exp()
                        inv = Decimal("1") / (Decimal("1") + ez)
                        s = inv
                        one_minus_s = ez * inv
                    val = b * p * one_minus_s - Decimal("1")
                    deriv = b * one_minus_s + (b * b * p * s * one_minus_s)
                    return val, deriv

                lo = Decimal("1e-9")
                hi = max(Decimal("1") / b, self.price_bounds[1])
                while g(hi)[0] <= Decimal("0"):
                    hi *= Decimal("2")

                p = (lo + hi) * Decimal("0.5")
                tol = Decimal("1e-24")
                for _ in range(200):
                    fv, dfv = g(p)
                    if abs(fv) <= tol:
                        return p, True
                    if fv < Decimal("0"):
                        lo = p
                    else:
                        hi = p
                    if (hi - lo) <= tol:
                        return (lo + hi) * Decimal("0.5"), True
                    cand = p - fv / dfv if dfv != Decimal("0") else (lo + hi) * Decimal("0.5")
                    p = cand if lo < cand < hi else (lo + hi) * Decimal("0.5")
                return (lo + hi) * Decimal("0.5"), True

        raise ElasticityFitError(f"Unsupported demand model: {self.model_type}")


def fit_demand_model(
    order_book: Sequence[OrderBookPoint],
    *,
    model_type: DemandModelType = DemandModelType.LOGIT,
    term_sheet: BondTermSheet | None = None,
    settlement_date: date | None = None,
    market_size: Decimal | int | str | None = None,
) -> FittedDemandModel:
    """Fit a deterministic demand curve to order-book observations."""
    if len(order_book) < 2:
        raise ElasticityFitError("At least 2 order-book observations are required")

    prices: list[Decimal] = []
    quantities: list[Decimal] = []
    for pt in order_book:
        if pt.price is not None:
            px = pt.price
        else:
            if term_sheet is None or settlement_date is None:
                raise ElasticityFitError("Yield-based order book requires term_sheet and settlement_date")
            assert pt.ytm is not None
            px = price_bond(term_sheet, settlement_date, pt.ytm, include_option_yields=False).clean_price
        if px <= Decimal("0"):
            raise ElasticityFitError(f"Resolved order-book price must be > 0, got {px}")
        prices.append(px)
        quantities.append(pt.quantity)

    p_min, p_max = min(prices), max(prices)
    if p_min == p_max:
        raise ElasticityFitError("Order-book prices cannot all be identical")

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        if model_type == DemandModelType.LINEAR:
            intercept, slope_signed = _ols_simple(prices, quantities)
            slope = -slope_signed
            if slope <= Decimal("0") or intercept <= Decimal("0"):
                raise ElasticityFitError(
                    "Linear demand fit violates downward-sloping normal demand (slope <= 0)"
                )
            preds = [max(Decimal("0"), intercept - slope * p) for p in prices]
            r2, rmse = _goodness_of_fit(quantities, preds)
            return FittedDemandModel(
                DemandModelType.LINEAR,
                {"intercept": intercept, "slope": slope},
                r_squared=r2,
                rmse=rmse,
                price_bounds=(p_min, p_max),
            )

        if model_type == DemandModelType.SEMI_LOG:
            log_q = [q.ln() for q in quantities]
            ln_a, slope_signed = _ols_simple(prices, log_q)
            beta = -slope_signed
            if beta <= Decimal("0"):
                raise ElasticityFitError("Semi-log demand fit violates downward-sloping demand (beta <= 0)")
            a = ln_a.exp()
            preds = [a * (-beta * p).exp() for p in prices]
            r2, rmse = _goodness_of_fit(quantities, preds)
            return FittedDemandModel(
                DemandModelType.SEMI_LOG,
                {"scale_a": a, "beta": beta},
                r_squared=r2,
                rmse=rmse,
                price_bounds=(p_min, p_max),
            )

        if model_type == DemandModelType.CONSTANT_ELASTICITY:
            log_p = [p.ln() for p in prices]
            log_q = [q.ln() for q in quantities]
            ln_a, beta = _ols_simple(log_p, log_q)
            if beta >= Decimal("0"):
                raise ElasticityFitError(
                    f"Constant-elasticity fit violates downward-sloping demand (elasticity={beta} >= 0)"
                )
            a = ln_a.exp()
            preds = [a * (p ** beta) for p in prices]
            r2, rmse = _goodness_of_fit(quantities, preds)
            return FittedDemandModel(
                DemandModelType.CONSTANT_ELASTICITY,
                {"scale_a": a, "beta": beta},
                r_squared=r2,
                rmse=rmse,
                price_bounds=(p_min, p_max),
            )

        if model_type == DemandModelType.LOGIT:
            q_max = max(quantities)

            def eval_logit_for_m(m_val: Decimal) -> tuple[Decimal, Decimal, Decimal]:
                logits = [((m_val - q) / q).ln() for q in quantities]
                alpha, beta = _ols_simple(prices, logits)
                sse = Decimal("0")
                for p, q in zip(prices, quantities):
                    z = alpha + beta * p
                    pred = Decimal("0") if z > Decimal("100") else (m_val if z < Decimal("-100") else m_val / (Decimal("1") + z.exp()))
                    diff = q - pred
                    sse += diff * diff
                return sse, alpha, beta

            if market_size is not None:
                m_opt = to_decimal(market_size, field_name="market_size")
                if m_opt <= q_max:
                    raise ElasticityFitError(f"market_size ({m_opt}) must exceed max quantity ({q_max})")
                _, alpha_opt, beta_opt = eval_logit_for_m(m_opt)
            else:
                # Deterministic golden-section search in log-headroom space over [0.01*q_max, 25*q_max]
                phi = (Decimal("5").sqrt() - Decimal("1")) / Decimal("2")
                lo_u = (Decimal("0.01") * q_max).ln()
                hi_u = (Decimal("25") * q_max).ln()
                c_u = hi_u - phi * (hi_u - lo_u)
                d_u = lo_u + phi * (hi_u - lo_u)
                fc = eval_logit_for_m(q_max + c_u.exp())[0]
                fd = eval_logit_for_m(q_max + d_u.exp())[0]
                for _ in range(70):
                    if (hi_u - lo_u) < Decimal("1e-12"):
                        break
                    if fc < fd:
                        hi_u = d_u
                        d_u = c_u
                        fd = fc
                        c_u = hi_u - phi * (hi_u - lo_u)
                        fc = eval_logit_for_m(q_max + c_u.exp())[0]
                    else:
                        lo_u = c_u
                        c_u = d_u
                        fc = fd
                        d_u = lo_u + phi * (hi_u - lo_u)
                        fd = eval_logit_for_m(q_max + d_u.exp())[0]
                m_opt = q_max + ((lo_u + hi_u) * Decimal("0.5")).exp()
                _, alpha_opt, beta_opt = eval_logit_for_m(m_opt)

            if beta_opt <= Decimal("0"):
                raise ElasticityFitError(
                    f"Logit demand fit violates downward-sloping demand (beta={beta_opt} <= 0)"
                )

            preds = [m_opt / (Decimal("1") + (alpha_opt + beta_opt * p).exp()) for p in prices]
            r2, rmse = _goodness_of_fit(quantities, preds)
            return FittedDemandModel(
                DemandModelType.LOGIT,
                {"market_size": m_opt, "alpha": alpha_opt, "beta": beta_opt},
                r_squared=r2,
                rmse=rmse,
                price_bounds=(p_min, p_max),
            )

    raise ElasticityFitError(f"Unsupported demand model: {model_type}")


def analyze_demand(
    order_book: Sequence[OrderBookPoint],
    *,
    target_price: Decimal | int | str | None = None,
    model_type: DemandModelType = DemandModelType.LOGIT,
    term_sheet: BondTermSheet | None = None,
    settlement_date: date | None = None,
    market_size: Decimal | int | str | None = None,
    grid_points: int = 11,
) -> DemandAnalysisResult:
    """Fit demand model, evaluate elasticity at target price, find P*, and generate sensitivity table."""
    fitted = fit_demand_model(
        order_book,
        model_type=model_type,
        term_sheet=term_sheet,
        settlement_date=settlement_date,
        market_size=market_size,
    )
    opt_price, has_interior = fitted.revenue_maximizing_price()
    if target_price is None:
        tgt_p = (fitted.price_bounds[0] + fitted.price_bounds[1]) * Decimal("0.5")
    else:
        tgt_p = to_decimal(target_price, field_name="target_price")

    with localcontext() as ctx:
        ctx.prec = _PREC
        ctx.rounding = ROUND_HALF_EVEN

        pred_q = fitted.predict(tgt_p)
        exp_rev = tgt_p * pred_q
        elas_p = fitted.elasticity(tgt_p)

        opt_q = fitted.predict(opt_price)
        max_rev = opt_price * opt_q
        elas_opt = fitted.elasticity(opt_price)

        yield_elas: Decimal | None = None
        opt_ytm: Decimal | None = None
        if term_sheet is not None and settlement_date is not None:
            y_tgt = solve_ytm(term_sheet, settlement_date, tgt_p, price_type="clean")
            pr_tgt = price_bond(term_sheet, settlement_date, y_tgt, include_option_yields=False)
            risk_tgt = compute_risk(term_sheet, settlement_date, y_tgt, method="analytical")
            # e_y = (y/Q)*(dQ/dy) = e_P * (y/P_clean) * dP_clean/dy = e_P * (-D_mod * P_dirty * y / P_clean)
            yield_elas = elas_p * (-risk_tgt.modified_duration * pr_tgt.dirty_price * y_tgt / tgt_p)
            opt_ytm = solve_ytm(term_sheet, settlement_date, opt_price, price_type="clean")

        # Sensitivity table spanning observed bounds and optimal price
        low_p = min(fitted.price_bounds[0], opt_price, tgt_p) * Decimal("0.97")
        high_p = max(fitted.price_bounds[1], opt_price, tgt_p) * Decimal("1.03")
        if fitted.model_type == DemandModelType.LINEAR:
            max_valid = (fitted.parameters["intercept"] / fitted.parameters["slope"]) * Decimal("0.99")
            high_p = min(high_p, max_valid)
        n_pts = max(3, grid_points)
        step = (high_p - low_p) / Decimal(n_pts - 1)
        grid = [low_p + step * Decimal(i) for i in range(n_pts)]
        if all(abs(p - opt_price) > Decimal("1e-8") for p in grid):
            grid.append(opt_price)
        grid.sort()

        rows: list[SensitivityRow] = []
        for p in grid:
            q = fitted.predict(p)
            rev = p * q
            e = fitted.elasticity(p)
            mr = q * (Decimal("1") + e)
            ytm_val = (
                solve_ytm(term_sheet, settlement_date, p, price_type="clean")
                if (term_sheet is not None and settlement_date is not None)
                else None
            )
            rows.append(
                SensitivityRow(
                    price=p,
                    ytm=ytm_val,
                    demand=q,
                    revenue=rev,
                    elasticity=e,
                    marginal_revenue=mr,
                    is_optimal=(abs(p - opt_price) <= Decimal("1e-9")),
                )
            )

    assumptions = (
        f"Demand modeled with deterministic {model_type.value} functional form in Decimal(prec=50).",
        "Downward-sloping normal demand enforced: dQ/dP < 0 across feasible positive prices.",
        "Issuer gross proceeds maximized as R(P) = P * Q(P); interior optimum satisfies dR/dP = 0 <=> |elasticity(P*)| = 1.",
        "When Constant-Elasticity is selected with beta != -1, R(P) has no interior stationary point and optimizes on the observed price band.",
    )

    return DemandAnalysisResult(
        model_type=model_type,
        parameters=fitted.parameters,
        r_squared=fitted.r_squared,
        rmse=fitted.rmse,
        target_price=tgt_p,
        predicted_demand=pred_q,
        expected_revenue=exp_rev,
        price_elasticity=elas_p,
        yield_elasticity=yield_elas,
        optimal_price=opt_price,
        optimal_ytm=opt_ytm,
        optimal_demand=opt_q,
        max_revenue=max_rev,
        elasticity_at_optimal=elas_opt,
        has_interior_optimum=has_interior,
        sensitivity_table=tuple(rows),
        assumptions=assumptions,
    )


def load_order_book_csv(source: str | Path) -> list[OrderBookPoint]:
    """Load order-book observations from CSV file path or raw CSV text."""
    if isinstance(source, Path) or ("\n" not in source and Path(source).exists()):
        content = Path(source).read_text(encoding="utf-8")
    else:
        content = source

    reader = csv.DictReader(io.StringIO(content.strip()))
    if not reader.fieldnames:
        raise ElasticityFitError("Order-book CSV is empty or missing headers")

    cols = {c.strip().lower(): c for c in reader.fieldnames if c}
    qty_col = cols.get("quantity") or cols.get("demand") or cols.get("qty")
    px_col = cols.get("price") or cols.get("clean_price")
    ytm_col = cols.get("ytm") or cols.get("yield")
    if not qty_col or (not px_col and not ytm_col):
        raise ElasticityFitError("Order-book CSV requires quantity/demand and price or ytm column")

    points: list[OrderBookPoint] = []
    for row in reader:
        qty = (row.get(qty_col) or "").strip()
        px = (row.get(px_col) or "").strip() if px_col else ""
        y = (row.get(ytm_col) or "").strip() if ytm_col else ""
        points.append(
            OrderBookPoint(
                quantity=qty,  # type: ignore[arg-type]
                price=px if px else None,  # type: ignore[arg-type]
                ytm=y if y else None,  # type: ignore[arg-type]
            )
        )
    return points


def load_order_book_json(source: str | Path) -> list[OrderBookPoint]:
    """Load order-book observations from JSON file path or raw JSON text."""
    if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("[") and Path(source).exists()):
        text = Path(source).read_text(encoding="utf-8")
    else:
        text = str(source)
    try:
        items = json.loads(text, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise ElasticityFitError(f"Malformed order-book JSON: {exc}") from exc
    if not isinstance(items, list):
        raise ElasticityFitError("Order-book JSON must be a list of objects")
    points: list[OrderBookPoint] = []
    for item in items:
        if not isinstance(item, dict) or "quantity" not in item:
            raise ElasticityFitError("Each order-book JSON entry must contain 'quantity'")
        points.append(
            OrderBookPoint(
                quantity=item["quantity"],
                price=item.get("price"),
                ytm=item.get("ytm"),
            )
        )
    return points

