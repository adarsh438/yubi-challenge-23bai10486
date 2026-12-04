"""Yield curve ingestion, strict validation, and Decimal interpolation."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path
from typing import Iterable, Sequence

from bond_engine.errors import CurveValidationError, ValidationError
from bond_engine.models import (
    CompoundingConvention,
    DayCountConvention,
    InterpolationMethod,
    to_decimal,
)
from bond_engine.schedule.day_count import year_fraction

_PREC = 50
_TENOR_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*([DWMYdwmy])\s*$")


def parse_tenor_years(
    raw: str | int | Decimal,
    *,
    as_of_date: date | None = None,
    day_count: DayCountConvention = DayCountConvention.ACT_365F,
) -> Decimal:
    """Parse a tenor specification ('6M', '2Y', '90D', ISO date, or numeric years) to Decimal years."""
    if isinstance(raw, float):
        raise CurveValidationError(f"Curve tenor cannot be float ({raw!r}); use str, int, or Decimal")
    if isinstance(raw, (int, Decimal)):
        t = to_decimal(raw, field_name="tenor_years")
        if t <= Decimal("0"):
            raise CurveValidationError(f"Curve tenor must be strictly positive, got {t}")
        return t

    if not isinstance(raw, str) or not raw.strip():
        raise CurveValidationError(f"Empty or invalid tenor: {raw!r}")

    text = raw.strip()
    m = _TENOR_RE.match(text)
    if m:
        num = to_decimal(m.group(1), field_name="tenor_magnitude")
        unit = m.group(2).upper()
        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN
            if unit == "D":
                t = num / Decimal("365")
            elif unit == "W":
                t = (num * Decimal("7")) / Decimal("365")
            elif unit == "M":
                t = num / Decimal("12")
            else:  # "Y"
                t = num
        if t <= Decimal("0"):
            raise CurveValidationError(f"Curve tenor must be strictly positive, got {text!r}")
        return t

    # Try ISO date if as_of_date is supplied
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            target_dt = date.fromisoformat(text)
        except ValueError as exc:
            raise CurveValidationError(f"Invalid ISO date tenor: {text!r}") from exc
        if as_of_date is None:
            raise CurveValidationError(f"ISO date tenor {text!r} requires as_of_date")
        if target_dt <= as_of_date:
            raise CurveValidationError(f"Curve date {target_dt} must be after as_of_date {as_of_date}")
        return year_fraction(as_of_date, target_dt, day_count)

    # Numeric string in years
    try:
        t = to_decimal(text, field_name="tenor_years")
    except ValidationError as exc:
        raise CurveValidationError(exc.message, details=exc.details) from exc
    if t <= Decimal("0"):
        raise CurveValidationError(f"Curve tenor must be strictly positive, got {t}")
    return t


@dataclass(frozen=True, slots=True)
class CurvePoint:
    """Single zero-curve knot point."""

    tenor_years: Decimal
    rate: Decimal

    def __post_init__(self) -> None:
        try:
            t = to_decimal(self.tenor_years, field_name="tenor_years")
            r = to_decimal(self.rate, field_name="rate")
        except ValidationError as exc:
            raise CurveValidationError(exc.message, details=exc.details) from exc
        if t <= Decimal("0"):
            raise CurveValidationError(f"Curve point tenor must be > 0, got {t}")
        object.__setattr__(self, "tenor_years", t)
        object.__setattr__(self, "rate", r)


class YieldCurve:
    """Validated zero-rate yield curve with Linear, Log-Linear, and Cubic Spline interpolation."""

    def __init__(
        self,
        points: Sequence[CurvePoint],
        *,
        interpolation: InterpolationMethod = InterpolationMethod.LINEAR,
        compounding: CompoundingConvention = CompoundingConvention.CONTINUOUS,
        as_of_date: date | None = None,
    ) -> None:
        if not points:
            raise CurveValidationError("Yield curve must contain at least one point")

        validated: list[CurvePoint] = []
        for pt in points:
            if not isinstance(pt, CurvePoint):
                raise CurveValidationError(f"Expected CurvePoint, got {type(pt).__name__}")
            if compounding == CompoundingConvention.ANNUAL and pt.rate <= Decimal("-1"):
                raise CurveValidationError(f"Annual compounded rate must be > -1, got {pt.rate}")
            validated.append(pt)

        for i in range(1, len(validated)):
            prev_t = validated[i - 1].tenor_years
            curr_t = validated[i].tenor_years
            if curr_t == prev_t:
                raise CurveValidationError(f"Duplicate curve tenor: {curr_t}")
            if curr_t < prev_t:
                raise CurveValidationError(
                    f"Unsorted / non-increasing curve tenors: {prev_t} followed by {curr_t}"
                )

        self.points: tuple[CurvePoint, ...] = tuple(validated)
        self.interpolation = InterpolationMethod(interpolation)
        self.compounding = CompoundingConvention(compounding)
        self.as_of_date = as_of_date
        self._tenors: tuple[Decimal, ...] = tuple(p.tenor_years for p in self.points)
        self._rates: tuple[Decimal, ...] = tuple(p.rate for p in self.points)
        self._log_dfs: tuple[Decimal, ...] = self._precompute_log_dfs()
        self._spline_m: tuple[Decimal, ...] = (
            self._fit_natural_cubic_spline()
            if self.interpolation == InterpolationMethod.CUBIC
            else ()
        )

    def _precompute_log_dfs(self) -> tuple[Decimal, ...]:
        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN
            res: list[Decimal] = []
            for p in self.points:
                if self.compounding == CompoundingConvention.CONTINUOUS:
                    res.append(-p.rate * p.tenor_years)
                else:
                    res.append(-p.tenor_years * (Decimal("1") + p.rate).ln())
            return tuple(res)

    def _fit_natural_cubic_spline(self) -> tuple[Decimal, ...]:
        """Compute second derivatives M_i for natural cubic spline using Thomas algorithm."""
        n = len(self._tenors)
        if n <= 2:
            return tuple(Decimal("0") for _ in range(n))

        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN

            x = self._tenors
            y = self._rates
            h = [x[i + 1] - x[i] for i in range(n - 1)]

            # Tridiagonal system for interior second derivatives M_1 ... M_{n-2} (M_0 = M_{n-1} = 0)
            m_count = n - 2
            a = [Decimal("0")] * m_count
            b = [Decimal("0")] * m_count
            c = [Decimal("0")] * m_count
            rhs = [Decimal("0")] * m_count

            for j in range(m_count):
                i = j + 1
                a[j] = h[i - 1]
                b[j] = Decimal("2") * (h[i - 1] + h[i])
                c[j] = h[i]
                rhs[j] = Decimal("6") * (
                    (y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1]
                )

            # Forward elimination
            for j in range(1, m_count):
                w = a[j] / b[j - 1]
                b[j] = b[j] - w * c[j - 1]
                rhs[j] = rhs[j] - w * rhs[j - 1]

            # Back substitution
            interior = [Decimal("0")] * m_count
            interior[-1] = rhs[-1] / b[-1]
            for j in range(m_count - 2, -1, -1):
                interior[j] = (rhs[j] - c[j] * interior[j + 1]) / b[j]

            return (Decimal("0"), *interior, Decimal("0"))

    def _find_segment(self, t: Decimal) -> int:
        """Return lower knot index i such that x[i] <= t <= x[i+1]."""
        lo, hi = 0, len(self._tenors) - 2
        while lo <= hi:
            mid = (lo + hi) // 2
            if self._tenors[mid] <= t <= self._tenors[mid + 1]:
                return mid
            if t < self._tenors[mid]:
                hi = mid - 1
            else:
                lo = mid + 1
        return max(0, min(len(self._tenors) - 2, lo))

    def zero_rate(self, tenor_years: Decimal | int | str) -> Decimal:
        """Evaluate interpolated zero rate at `tenor_years`."""
        t = to_decimal(tenor_years, field_name="tenor_years")
        if t < Decimal("0"):
            raise CurveValidationError(f"Query tenor cannot be negative, got {t}")
        if t == Decimal("0"):
            return self._rates[0]

        if len(self._tenors) == 1 or t <= self._tenors[0]:
            return self._rates[0]
        if t >= self._tenors[-1]:
            return self._rates[-1]

        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN

            i = self._find_segment(t)
            x0, x1 = self._tenors[i], self._tenors[i + 1]
            if t == x0:
                return self._rates[i]
            if t == x1:
                return self._rates[i + 1]

            dx = x1 - x0
            if self.interpolation == InterpolationMethod.LINEAR:
                y0, y1 = self._rates[i], self._rates[i + 1]
                return y0 + (y1 - y0) * ((t - x0) / dx)

            if self.interpolation == InterpolationMethod.LOG_LINEAR:
                # Linearly interpolate ln(DF(t)) then convert back to zero rate.
                w = (t - x0) / dx
                log_df = (Decimal("1") - w) * self._log_dfs[i] + w * self._log_dfs[i + 1]
                if self.compounding == CompoundingConvention.CONTINUOUS:
                    return -log_df / t
                return (-log_df / t).exp() - Decimal("1")

            if self.interpolation == InterpolationMethod.CUBIC:
                if len(self._tenors) == 2:
                    y0, y1 = self._rates[i], self._rates[i + 1]
                    return y0 + (y1 - y0) * ((t - x0) / dx)
                m0, m1 = self._spline_m[i], self._spline_m[i + 1]
                y0, y1 = self._rates[i], self._rates[i + 1]
                a = x1 - t
                b = t - x0
                six = Decimal("6")
                return (
                    (m0 * a * a * a) / (six * dx)
                    + (m1 * b * b * b) / (six * dx)
                    + (y0 - (m0 * dx * dx) / six) * (a / dx)
                    + (y1 - (m1 * dx * dx) / six) * (b / dx)
                )

            raise CurveValidationError(f"Unsupported interpolation method: {self.interpolation}")

    def discount_factor(
        self,
        tenor_years: Decimal | int | str,
        *,
        z_spread: Decimal | int | str = Decimal("0"),
    ) -> Decimal:
        """Compute exact Decimal discount factor DF(t; z_spread)."""
        t = to_decimal(tenor_years, field_name="tenor_years")
        z = to_decimal(z_spread, field_name="z_spread")
        if t < Decimal("0"):
            raise CurveValidationError(f"Query tenor cannot be negative, got {t}")
        if t == Decimal("0"):
            return Decimal("1")

        with localcontext() as ctx:
            ctx.prec = _PREC
            ctx.rounding = ROUND_HALF_EVEN

            if (
                self.interpolation == InterpolationMethod.LOG_LINEAR
                and z == Decimal("0")
                and self._tenors[0] <= t <= self._tenors[-1]
                and len(self._tenors) >= 2
            ):
                i = self._find_segment(t)
                x0, x1 = self._tenors[i], self._tenors[i + 1]
                w = (t - x0) / (x1 - x0)
                log_df = (Decimal("1") - w) * self._log_dfs[i] + w * self._log_dfs[i + 1]
                return log_df.exp()

            r = self.zero_rate(t)
            if self.compounding == CompoundingConvention.CONTINUOUS:
                return (-(r + z) * t).exp()
            base = Decimal("1") + r + z
            if base <= Decimal("0"):
                raise CurveValidationError(f"Effective annual rate 1 + r + z must be > 0, got {base}")
            return base ** (-t)

    @classmethod
    def from_csv(
        cls,
        source: str | Path,
        *,
        interpolation: InterpolationMethod = InterpolationMethod.LINEAR,
        compounding: CompoundingConvention = CompoundingConvention.CONTINUOUS,
        as_of_date: date | None = None,
        day_count: DayCountConvention = DayCountConvention.ACT_365F,
    ) -> "YieldCurve":
        """Load and strictly validate a yield curve from a CSV file path or raw CSV text."""
        if isinstance(source, Path) or ("\n" not in source and Path(source).exists()):
            content = Path(source).read_text(encoding="utf-8")
        else:
            content = source

        reader = csv.DictReader(io.StringIO(content.strip()))
        if not reader.fieldnames:
            raise CurveValidationError("CSV yield curve is empty or missing headers")

        fields = {name.strip().lower(): name for name in reader.fieldnames if name}
        tenor_col = fields.get("tenor") or fields.get("tenor_years") or fields.get("date")
        rate_col = fields.get("rate") or fields.get("zero_rate")
        if not tenor_col or not rate_col:
            raise CurveValidationError(
                "CSV must contain tenor/tenor_years/date and rate/zero_rate columns",
                details={"found_columns": list(fields.keys())},
            )

        points: list[CurvePoint] = []
        for row_num, row in enumerate(reader, start=2):
            raw_t = (row.get(tenor_col) or "").strip()
            raw_r = (row.get(rate_col) or "").strip()
            if not raw_t or not raw_r:
                raise CurveValidationError(f"Missing tenor or rate at CSV row {row_num}")
            t = parse_tenor_years(raw_t, as_of_date=as_of_date, day_count=day_count)
            try:
                r = to_decimal(raw_r, field_name=f"rate_row_{row_num}")
            except ValidationError as exc:
                raise CurveValidationError(exc.message, details=exc.details) from exc
            points.append(CurvePoint(tenor_years=t, rate=r))

        return cls(
            points,
            interpolation=interpolation,
            compounding=compounding,
            as_of_date=as_of_date,
        )

    @classmethod
    def from_json(
        cls,
        source: str | Path,
        *,
        interpolation: InterpolationMethod | None = None,
        compounding: CompoundingConvention | None = None,
        day_count: DayCountConvention = DayCountConvention.ACT_365F,
    ) -> "YieldCurve":
        """Load and strictly validate a yield curve from JSON file path or JSON string."""
        if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("{") and Path(source).exists()):
            text = Path(source).read_text(encoding="utf-8")
        else:
            text = str(source)

        try:
            payload = json.loads(text, parse_float=Decimal)
        except json.JSONDecodeError as exc:
            raise CurveValidationError(f"Malformed JSON yield curve: {exc}") from exc

        if not isinstance(payload, dict) or "points" not in payload:
            raise CurveValidationError("JSON yield curve must be an object with a 'points' list")

        as_of_raw = payload.get("as_of_date")
        as_of = date.fromisoformat(as_of_raw) if as_of_raw else None
        interp = interpolation or InterpolationMethod(payload.get("interpolation", InterpolationMethod.LINEAR.value))
        comp = compounding or CompoundingConvention(payload.get("compounding", CompoundingConvention.CONTINUOUS.value))

        raw_points = payload["points"]
        if not isinstance(raw_points, list) or not raw_points:
            raise CurveValidationError("JSON 'points' must be a non-empty list")

        points: list[CurvePoint] = []
        for idx, item in enumerate(raw_points):
            if not isinstance(item, dict):
                raise CurveValidationError(f"Curve point {idx} must be an object")
            raw_t = item.get("tenor") if "tenor" in item else item.get("tenor_years", item.get("date"))
            raw_r = item.get("rate") if "rate" in item else item.get("zero_rate")
            if raw_t is None or raw_r is None:
                raise CurveValidationError(f"Curve point {idx} missing tenor or rate")
            t = parse_tenor_years(raw_t, as_of_date=as_of, day_count=day_count)
            r = to_decimal(raw_r, field_name=f"rate_{idx}")
            points.append(CurvePoint(tenor_years=t, rate=r))

        return cls(points, interpolation=interp, compounding=comp, as_of_date=as_of)
