"""Fixed advance-purchase booking horizons and Series A / Series B period mapping."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from db.connection import PeriodType

FIXED_HORIZONS: tuple[int, ...] = (1, 7, 14, 21, 30, 45, 60)
HEADLINE_HORIZON: int = 21

SeriesType = Literal["A", "B"]


def validate_horizon(horizon_days: int) -> int:
    """Ensure horizon_days belongs to the fixed sampling schedule."""
    if horizon_days not in FIXED_HORIZONS:
        raise ValueError(
            f"Unsupported horizon_days={horizon_days}; must be one of {FIXED_HORIZONS}."
        )
    return horizon_days


def compute_departure_date(collection_date: date, horizon_days: int) -> date:
    """Return the target departure date for a collection date and booking horizon."""
    validate_horizon(horizon_days)
    return collection_date + timedelta(days=horizon_days)


def format_period_id(ref_date: date, period_type: PeriodType) -> str:
    """Convert a calendar date into a canonical period_id ('YYYY-Www' or 'YYYY-MM-DD')."""
    if period_type == "weekly":
        iso = ref_date.isocalendar()
        return f"{iso.year:04d}-W{iso.week:02d}"
    if period_type == "daily":
        return ref_date.isoformat()
    raise ValueError(f"Unsupported period_type={period_type!r}")


def period_id_for_series(
    collection_date: date,
    departure_date: date,
    series_type: SeriesType,
    period_type: PeriodType,
) -> str:
    """Map an observation's dates to its Series A or Series B period_id.

    - Series A (Headline): fixed booking horizon, departure date moves with calendar;
      indexed by collection_date period.
    - Series B (Advance-Purchase Curve): fixed departure date, booking horizon counts down;
      indexed by departure_date period.
    """
    if series_type == "A":
        return format_period_id(collection_date, period_type)
    if series_type == "B":
        return format_period_id(departure_date, period_type)
    raise ValueError(f"Invalid series_type={series_type!r}; must be 'A' or 'B'.")
