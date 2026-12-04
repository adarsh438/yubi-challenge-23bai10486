"""Pydantic v2 request and response schemas for the FastAPI interface."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from bond_engine.calendar import BusinessDayConvention
from bond_engine.elasticity import DemandModelType
from bond_engine.models import (
    AmortizationStep,
    BondTermSheet,
    CompoundingConvention,
    DayCountConvention,
    Frequency,
    InterpolationMethod,
    OptionPoint,
    StructureType,
    StubRule,
    to_decimal,
)


def _parse_api_decimal(v: object, field_name: str) -> Decimal:
    if isinstance(v, float):
        # Convert JSON float token safely via str before enforcing finite Decimal
        return to_decimal(str(v), field_name=field_name)
    return to_decimal(v, field_name=field_name)  # type: ignore[arg-type]


class AmortizationStepIn(BaseModel):
    payment_date: date
    principal_amount: Decimal

    @field_validator("principal_amount", mode="before")
    @classmethod
    def _val_prin(cls, v: object) -> Decimal:
        return _parse_api_decimal(v, "principal_amount")


class OptionPointIn(BaseModel):
    option_date: date
    price: Decimal = Decimal("100")

    @field_validator("price", mode="before")
    @classmethod
    def _val_price(cls, v: object) -> Decimal:
        return _parse_api_decimal(v, "option_price")


class BondTermSheetIn(BaseModel):
    bond_id: str = Field(..., min_length=1)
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
    amortization_schedule: list[AmortizationStepIn] = Field(default_factory=list)
    call_schedule: list[OptionPointIn] = Field(default_factory=list)
    put_schedule: list[OptionPointIn] = Field(default_factory=list)

    @field_validator("face_value", "coupon_rate", mode="before")
    @classmethod
    def _val_dec(cls, v: object, info: object) -> Decimal:
        return _parse_api_decimal(v, getattr(info, "field_name", "value"))

    def to_domain(self) -> BondTermSheet:
        return BondTermSheet(
            bond_id=self.bond_id,
            issue_date=self.issue_date,
            maturity_date=self.maturity_date,
            face_value=self.face_value,
            coupon_rate=self.coupon_rate,
            frequency=self.frequency,
            first_coupon_date=self.first_coupon_date,
            penultimate_coupon_date=self.penultimate_coupon_date,
            dated_date=self.dated_date,
            day_count=self.day_count,
            business_day_convention=self.business_day_convention,
            calendar_id=self.calendar_id,
            end_of_month=self.end_of_month,
            stub_rule=self.stub_rule,
            ex_coupon_days=self.ex_coupon_days,
            structure=self.structure,
            amortization_schedule=tuple(
                AmortizationStep(payment_date=s.payment_date, principal_amount=s.principal_amount)
                for s in self.amortization_schedule
            ),
            call_schedule=tuple(
                OptionPoint(option_date=c.option_date, price=c.price) for c in self.call_schedule
            ),
            put_schedule=tuple(
                OptionPoint(option_date=p.option_date, price=p.price) for p in self.put_schedule
            ),
        )


class CurvePointIn(BaseModel):
    tenor: str
    rate: Decimal

    @field_validator("rate", mode="before")
    @classmethod
    def _val_rate(cls, v: object) -> Decimal:
        return _parse_api_decimal(v, "rate")


class YieldCurveIn(BaseModel):
    points: list[CurvePointIn]
    interpolation: InterpolationMethod = InterpolationMethod.LINEAR
    compounding: CompoundingConvention = CompoundingConvention.CONTINUOUS
    as_of_date: date | None = None


class PriceRequest(BaseModel):
    bond: BondTermSheetIn
    settlement_date: date
    ytm: Decimal | None = None
    market_price: Decimal | None = None
    price_type: Literal["clean", "dirty"] = "clean"
    yield_curve: YieldCurveIn | None = None
    z_spread: Decimal | None = None

    @field_validator("ytm", "market_price", "z_spread", mode="before")
    @classmethod
    def _val_opt_dec(cls, v: object, info: object) -> Decimal | None:
        if v is None:
            return None
        return _parse_api_decimal(v, getattr(info, "field_name", "value"))


class BatchBondItemIn(BaseModel):
    bond: BondTermSheetIn
    ytm: Decimal | None = None
    market_price: Decimal | None = None
    settlement_date: date | None = None

    @field_validator("ytm", "market_price", mode="before")
    @classmethod
    def _val_opt(cls, v: object, info: object) -> Decimal | None:
        if v is None:
            return None
        return _parse_api_decimal(v, getattr(info, "field_name", "value"))


class BatchRequest(BaseModel):
    settlement_date: date
    items: list[BatchBondItemIn]
    mode: Literal["fast", "reference"] = "fast"
    price_type: Literal["clean", "dirty"] = "clean"


class OrderBookPointIn(BaseModel):
    quantity: Decimal
    price: Decimal | None = None
    ytm: Decimal | None = None

    @field_validator("quantity", "price", "ytm", mode="before")
    @classmethod
    def _val_ob(cls, v: object, info: object) -> Decimal | None:
        if v is None:
            return None
        return _parse_api_decimal(v, getattr(info, "field_name", "value"))


class ElasticityRequest(BaseModel):
    order_book: list[OrderBookPointIn]
    model_type: DemandModelType = DemandModelType.LOGIT
    target_price: Decimal | None = None
    market_size: Decimal | None = None
    bond: BondTermSheetIn | None = None
    settlement_date: date | None = None
    grid_points: int = Field(default=11, ge=3, le=51)

    @field_validator("target_price", "market_size", mode="before")
    @classmethod
    def _val_el(cls, v: object, info: object) -> Decimal | None:
        if v is None:
            return None
        return _parse_api_decimal(v, getattr(info, "field_name", "value"))

