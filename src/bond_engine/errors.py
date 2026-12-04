"""Typed domain exceptions for the High-Precision Bond Pricing Engine."""

from __future__ import annotations

from typing import Any


class BondEngineError(Exception):
    """Base exception for all bond pricing engine failures."""

    def __init__(self, message: str, *, code: str | None = None, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.__class__.__name__
        self.details = details or {}

    def __str__(self) -> str:
        if self.details:
            return f"[{self.code}] {self.message} ({self.details})"
        return f"[{self.code}] {self.message}"


class ValidationError(BondEngineError):
    """Raised when input arguments violate domain or numerical invariants."""


class InvalidTermSheetError(ValidationError):
    """Raised when bond term-sheet fields are malformed or mutually inconsistent."""


class InvalidMarketDataError(ValidationError):
    """Raised when market quotes, yields, or order-book inputs contain invalid values."""


class CurveValidationError(InvalidMarketDataError):
    """Raised on malformed, empty, duplicate-tenor, or unsorted yield curves."""


class InvalidPriceError(ValidationError):
    """Raised when a target clean or dirty price is outside valid domain bounds."""


class ScheduleGenerationError(BondEngineError):
    """Raised when cash-flow schedule construction cannot resolve valid dates."""


class DayCountError(BondEngineError):
    """Raised when a day-count convention cannot be evaluated on the given dates."""


class YieldConvergenceError(BondEngineError):
    """Raised when root-finding fails to bracket or converge to a yield or spread."""


class ElasticityFitError(BondEngineError):
    """Raised when demand data is malformed or violates downward-sloping assumptions."""


class FastPathError(BondEngineError):
    """Raised when vectorized fast-path inputs cannot be mapped cleanly."""

