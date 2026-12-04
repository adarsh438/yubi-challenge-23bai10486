"""Pluggable holiday calendar registry."""

from __future__ import annotations

from bond_engine.calendar.base import (
    BusinessDayConvention,
    CustomHolidayCalendar,
    HolidayCalendar,
    WeekendCalendar,
)
from bond_engine.calendar.india_nse import IndiaNSECalendar
from bond_engine.errors import ValidationError

_REGISTRY: dict[str, HolidayCalendar] = {
    "WEEKEND": WeekendCalendar(),
    "INDIA_NSE": IndiaNSECalendar(),
    "NSE": IndiaNSECalendar(),
}


def register_calendar(calendar: HolidayCalendar, *, alias: str | None = None) -> None:
    """Register a custom holiday calendar by canonical name or alias."""
    key = (alias or calendar.name).strip().upper()
    if not key:
        raise ValidationError("Calendar registry key must be non-empty")
    _REGISTRY[key] = calendar


def get_calendar(calendar_id: str) -> HolidayCalendar:
    """Resolve a registered holiday calendar by ID (case-insensitive)."""
    key = calendar_id.strip().upper()
    if key not in _REGISTRY:
        raise ValidationError(
            f"Unknown holiday calendar: {calendar_id!r}",
            details={"available": sorted(_REGISTRY.keys())},
        )
    return _REGISTRY[key]


def list_calendars() -> list[str]:
    """Return sorted registered calendar identifiers."""
    return sorted(_REGISTRY.keys())


__all__ = [
    "BusinessDayConvention",
    "CustomHolidayCalendar",
    "HolidayCalendar",
    "IndiaNSECalendar",
    "WeekendCalendar",
    "get_calendar",
    "list_calendars",
    "register_calendar",
]

