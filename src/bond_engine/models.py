"""Domain models and strict Decimal validation for the bond pricing engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Iterable

from bond_engine.calendar.base import BusinessDayConvention
from bond_engine.errors import InvalidTermSheetError, ValidationError


def to_decimal(value: Decimal | int | str, *, field_name: str = "value", allow_float: bool = False) -> Decimal:
    """Convert numeric input to a finite Decimal, rejecting NaN, Inf, bool, and float."""
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} cannot be a boolean")
    if isinstance(value, float):
        if not allow_float:
            raise ValidationError(
                f"{field_name} cannot be float ({value!r}); pass Decimal, str, or int for money precision"
            )
        value = str(value)
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"Invalid decimal for {field_name}: {value!r}") from exc

    if not dec.is_finite():
        raise ValidationError(f"{field_name} must be finite, got {value!r}")
    return dec


class Frequency(int, Enum):
    """Coupon payment frequency per year."""

    ZERO = 0
    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12

    @property
    def months_per_period(self) -> int:
        if self == Frequency.ZERO:
            return 0
        return 12 // self.value


class DayCountConvention(str, Enum):
    """Supported market day-count conventions."""

    THIRTY_360_US = "30/360_US"
    THIRTY_E_360 = "30E/360"
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT_ISDA"
    ACT_ACT_ICMA = "ACT/ACT_ICMA"


class StubRule(str, Enum):
    """Coupon schedule stub placement rule."""

    AUTO = "AUTO"
    SHORT_FIRST = "SHORT_FIRST"
    LONG_FIRST = "LONG_FIRST"
    SHORT_LAST = "SHORT_LAST"
    LONG_LAST = "LONG_LAST"
    NONE = "NONE"


class StructureType(str, Enum):
    """Principal repayment structure."""

    BULLET = "BULLET"
    AMORTIZING = "AMORTIZING"


class InterpolationMethod(str, Enum):
    """Yield curve interpolation method."""

    LINEAR = "LINEAR"
    LOG_LINEAR = "LOG_LINEAR"
    CUBIC = "CUBIC"


class CompoundingConvention(str, Enum):
    """Zero-rate compounding convention."""

    CONTINUOUS = "CONTINUOUS"
    ANNUAL = "ANNUAL"


@dataclass(frozen=True, slots=True)
class AmortizationStep:
    """Single principal amortization payment on a scheduled date."""

    payment_date: date
    principal_amount: Decimal

    def __post_init__(self) -> None:
        amt = to_decimal(self.principal_amount, field_name="principal_amount")
        if amt <= Decimal("0"):
            raise InvalidTermSheetError("Amortization principal_amount must be > 0")
        object.__setattr__(self, "principal_amount", amt)


@dataclass(frozen=True, slots=True)
class OptionPoint:
    """Call or put schedule point (price quoted per 100 face value)."""

    option_date: date
    price: Decimal = Decimal("100")

    def __post_init__(self) -> None:
        px = to_decimal(self.price, field_name="option_price")
        if px <= Decimal("0"):
            raise InvalidTermSheetError("Option price must be > 0")
        object.__setattr__(self, "price", px)


@dataclass(frozen=True, slots=True)
class BondTermSheet:
    """Immutable, strictly validated fixed-income bond term sheet."""

    bond_id: str
    issue_date: date
    maturity_date: date
    face_value: Decimal = Decimal("100")
    coupon_rate: Decimal = Decimal("0")
    frequency: Frequency = Frequency.SEMI_ANNUAL
    first_coupon_date: date | None = None
    penultimate_coupon_date: date | None = None
    dated_date: date | None = None
    day_count: DayCountConvention = DayCountConvention.ACT_ACT_ICMA
    business_day_convention: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    calendar_id: str = "WEEKEND"
    end_of_month: bool = True
    stub_rule: StubRule = StubRule.AUTO
    ex_coupon_days: int = 0
    structure: StructureType = StructureType.BULLET
    amortization_schedule: tuple[AmortizationStep, ...] = ()
    call_schedule: tuple[OptionPoint, ...] = ()
    put_schedule: tuple[OptionPoint, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.bond_id, str) or not self.bond_id.strip():
            raise InvalidTermSheetError("bond_id/ISIN must be a non-empty string")
        object.__setattr__(self, "bond_id", self.bond_id.strip())

        if not isinstance(self.issue_date, date) or not isinstance(self.maturity_date, date):
            raise InvalidTermSheetError("issue_date and maturity_date must be datetime.date instances")
        if self.maturity_date <= self.issue_date:
            raise InvalidTermSheetError(
                f"maturity_date ({self.maturity_date}) must be strictly after issue_date ({self.issue_date})"
            )

        face = to_decimal(self.face_value, field_name="face_value")
        if face <= Decimal("0"):
            raise InvalidTermSheetError(f"face_value must be > 0, got {face}")
        object.__setattr__(self, "face_value", face)

        coupon = to_decimal(self.coupon_rate, field_name="coupon_rate")
        if coupon < Decimal("0"):
            raise InvalidTermSheetError(f"coupon_rate cannot be negative, got {coupon}")
        object.__setattr__(self, "coupon_rate", coupon)

        if not isinstance(self.frequency, Frequency):
            object.__setattr__(self, "frequency", Frequency(self.frequency))

        if self.frequency == Frequency.ZERO and coupon != Decimal("0"):
            raise InvalidTermSheetError("Zero-coupon bond must have coupon_rate == 0")

        dated = self.dated_date or self.issue_date
        if dated < self.issue_date or dated >= self.maturity_date:
            raise InvalidTermSheetError(
                f"dated_date ({dated}) must satisfy issue_date <= dated_date < maturity_date"
            )
        object.__setattr__(self, "dated_date", dated)

        if self.first_coupon_date is not None:
            if not (dated < self.first_coupon_date <= self.maturity_date):
                raise InvalidTermSheetError(
                    f"first_coupon_date ({self.first_coupon_date}) must be in (dated_date, maturity_date]"
                )

        if self.penultimate_coupon_date is not None:
            if not (dated <= self.penultimate_coupon_date < self.maturity_date):
                raise InvalidTermSheetError(
                    f"penultimate_coupon_date ({self.penultimate_coupon_date}) must be in [dated_date, maturity_date)"
                )
            if self.first_coupon_date is not None and self.penultimate_coupon_date < self.first_coupon_date:
                raise InvalidTermSheetError("penultimate_coupon_date cannot precede first_coupon_date")

        if isinstance(self.ex_coupon_days, bool) or not isinstance(self.ex_coupon_days, int) or self.ex_coupon_days < 0:
            raise InvalidTermSheetError(f"ex_coupon_days must be a non-negative integer, got {self.ex_coupon_days!r}")

        if not isinstance(self.day_count, DayCountConvention):
            object.__setattr__(self, "day_count", DayCountConvention(self.day_count))
        if not isinstance(self.business_day_convention, BusinessDayConvention):
            object.__setattr__(
                self, "business_day_convention", BusinessDayConvention(self.business_day_convention)
            )
        if not isinstance(self.stub_rule, StubRule):
            object.__setattr__(self, "stub_rule", StubRule(self.stub_rule))
        if not isinstance(self.structure, StructureType):
            object.__setattr__(self, "structure", StructureType(self.structure))

        if not self.calendar_id or not self.calendar_id.strip():
            raise InvalidTermSheetError("calendar_id must be non-empty")
        object.__setattr__(self, "calendar_id", self.calendar_id.strip().upper())

        amort_tuple = tuple(sorted(self.amortization_schedule, key=lambda s: s.payment_date))
        object.__setattr__(self, "amortization_schedule", amort_tuple)

        if self.structure == StructureType.BULLET and amort_tuple:
            raise InvalidTermSheetError("BULLET bond cannot have an amortization_schedule")
        if self.structure == StructureType.AMORTIZING:
            if not amort_tuple:
                raise InvalidTermSheetError("AMORTIZING bond requires a non-empty amortization_schedule")
            seen_dates: set[date] = set()
            total_principal = Decimal("0")
            for step in amort_tuple:
                if step.payment_date <= dated or step.payment_date > self.maturity_date:
                    raise InvalidTermSheetError(
                        f"Amortization step date {step.payment_date} must lie in (dated_date, maturity_date]"
                    )
                if step.payment_date in seen_dates:
                    raise InvalidTermSheetError(f"Duplicate amortization date: {step.payment_date}")
                seen_dates.add(step.payment_date)
                total_principal += step.principal_amount
            if abs(total_principal - face) > Decimal("1e-9"):
                raise InvalidTermSheetError(
                    f"Amortization principal sum ({total_principal}) must equal face_value ({face})"
                )

        calls = tuple(sorted(self.call_schedule, key=lambda c: c.option_date))
        puts = tuple(sorted(self.put_schedule, key=lambda p: p.option_date))
        for opt in calls + puts:
            if opt.option_date <= dated or opt.option_date > self.maturity_date:
                raise InvalidTermSheetError(
                    f"Option date {opt.option_date} must lie in (dated_date, maturity_date]"
                )
        object.__setattr__(self, "call_schedule", calls)
        object.__setattr__(self, "put_schedule", puts)

    @property
    def effective_dated_date(self) -> date:
        return self.dated_date if self.dated_date is not None else self.issue_date

    def cache_key_tuple(self) -> tuple[object, ...]:
        """Return deterministic hashable tuple representing structural schedule fields."""
        return (
            self.issue_date,
            self.effective_dated_date,
            self.maturity_date,
            self.first_coupon_date,
            self.penultimate_coupon_date,
            self.face_value,
            self.coupon_rate,
            self.frequency,
            self.day_count,
            self.business_day_convention,
            self.calendar_id,
            self.end_of_month,
            self.stub_rule,
            self.ex_coupon_days,
            self.structure,
            self.amortization_schedule,
        )


@dataclass(frozen=True, slots=True)
class CashFlow:
    """Single deterministic bond cash-flow event."""

    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    unadjusted_start: date
    unadjusted_end: date
    year_fraction: Decimal
    period_fraction: Decimal
    outstanding_principal: Decimal
    coupon_amount: Decimal
    principal_amount: Decimal
    total_amount: Decimal
    is_stub: bool = False


@dataclass(frozen=True, slots=True)
class BondSchedule:
    """Generated coupon and principal cash-flow schedule with reference period metadata."""

    cash_flows: tuple[CashFlow, ...]
    accrual_periods: tuple[tuple[date, date, date, date, bool], ...] = field(default=())
    # Each entry: (unadj_start, unadj_end, ref_start, ref_end, is_stub)


@dataclass(frozen=True, slots=True)
class PricingResult:
    """Full pricing output in exact Decimal arithmetic."""

    bond_id: str
    settlement_date: date
    ytm: Decimal
    clean_price: Decimal
    dirty_price: Decimal
    accrued_interest: Decimal
    clean_price_pct: Decimal
    dirty_price_pct: Decimal
    accrued_interest_pct: Decimal
    is_ex_coupon: bool
    pv_sum_check: Decimal
    cash_flows: tuple[CashFlow, ...]
    ytc: Decimal | None = None
    ytc_worst_date: date | None = None
    ytp: Decimal | None = None
    ytw: Decimal | None = None


@dataclass(frozen=True, slots=True)
class RiskMetrics:
    """Interest-rate risk sensitivities."""

    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal
    method: str = "analytical"


def make_level_amortizing_schedule(
    payment_dates: Iterable[date],
    face_value: Decimal | int | str,
) -> tuple[AmortizationStep, ...]:
    """Create equal principal amortization steps summing exactly to face_value."""
    dates = sorted(payment_dates)
    if not dates:
        raise InvalidTermSheetError("payment_dates must be non-empty for amortizing schedule")
    face = to_decimal(face_value, field_name="face_value")
    n = len(dates)
    base = (face / Decimal(n)).quantize(Decimal("0.00000001"))
    steps: list[AmortizationStep] = []
    allocated = Decimal("0")
    for idx, dt in enumerate(dates):
        if idx < n - 1:
            amt = base
            allocated += amt
        else:
            amt = face - allocated
        steps.append(AmortizationStep(payment_date=dt, principal_amount=amt))
    return tuple(steps)

