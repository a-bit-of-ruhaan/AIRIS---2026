"""Nightly query specification generator across active routes, horizons, and sources."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Sequence

from db.connection import DatabaseConnection
from frame.horizons import FIXED_HORIZONS, compute_departure_date


@dataclass(frozen=True, slots=True)
class QuerySpec:
    """A single scheduled fare query for collection."""

    route_id: str
    origin: str
    destination: str
    stratum: str
    collection_date: date
    departure_date: date
    horizon_days: int
    source: str


def get_active_routes(conn: DatabaseConnection, as_of: date) -> list[Any]:
    """Return routes active in frame_membership on the given date, ordered by route_id."""
    as_of_iso = as_of.isoformat()
    rows = conn.execute(
        """
        SELECT DISTINCT
            r.route_id,
            r.origin,
            r.destination,
            r.stratum,
            r.size_measure,
            r.inclusion_prob,
            r.ht_weight,
            r.weight_provenance
        FROM route r
        INNER JOIN frame_membership fm ON fm.route_id = r.route_id
        WHERE fm.valid_from <= ?
          AND (fm.valid_to IS NULL OR fm.valid_to >= ?)
        ORDER BY r.route_id ASC
        """,
        (as_of_iso, as_of_iso),
    ).fetchall()
    return list(rows)


def generate_query_specs(
    conn: DatabaseConnection,
    collection_date: date,
    sources: Sequence[str],
    horizons: Sequence[int] = FIXED_HORIZONS,
) -> list[QuerySpec]:
    """Generate deterministic query specs: active_routes x horizons x active_sources."""
    if not sources:
        return []
    active_routes = get_active_routes(conn, collection_date)
    specs: list[QuerySpec] = []
    for route_row in active_routes:
        for horizon in horizons:
            dep_date = compute_departure_date(collection_date, horizon)
            for source in sources:
                specs.append(
                    QuerySpec(
                        route_id=str(route_row["route_id"]),
                        origin=str(route_row["origin"]),
                        destination=str(route_row["destination"]),
                        stratum=str(route_row["stratum"]),
                        collection_date=collection_date,
                        departure_date=dep_date,
                        horizon_days=horizon,
                        source=source,
                    )
                )
    return specs
