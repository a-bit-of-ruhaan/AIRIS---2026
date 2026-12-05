"""Level 1 elementary cell geometric means (cell_price table)."""

from __future__ import annotations

import json
import math
import sqlite3
from collections import defaultdict
from datetime import date

import numpy as np

from db.connection import PeriodType, get_period_type
from frame.horizons import HEADLINE_HORIZON, period_id_for_series


def compute_cell_prices(
    conn: sqlite3.Connection,
    *,
    series_type: str = "A",
    price_concept: str = "all_inclusive",
    horizon_filter: int | None = None,
    period_type: PeriodType | None = None,
) -> int:
    """Compute Level 1 geometric mean cell prices from valid non-duplicate non-outlier observations."""
    resolved_period_type = period_type or get_period_type(conn)
    effective_horizon = HEADLINE_HORIZON if (series_type == "A" and horizon_filter is None) else horizon_filter

    query = """
        SELECT
            o.obs_id,
            o.cell_id,
            o.collection_date,
            o.departure_date,
            o.price_used,
            o.base_fare,
            c.horizon_days
        FROM observation o
        INNER JOIN cell c ON c.cell_id = o.cell_id
        WHERE o.is_valid = 1
          AND o.is_duplicate = 0
          AND o.is_outlier = 0
          AND o.is_degraded_run = 0
    """
    params: list[object] = []
    if effective_horizon is not None:
        query += " AND c.horizon_days = ?"
        params.append(effective_horizon)

    rows = conn.execute(query, params).fetchall()

    grouped: dict[tuple[int, str], list[tuple[int, float]]] = defaultdict(list)
    for r in rows:
        col_d = date.fromisoformat(str(r["collection_date"]))
        dep_d = date.fromisoformat(str(r["departure_date"]))
        p_id = period_id_for_series(
            col_d,
            dep_d,
            "B" if series_type == "B" else "A",
            resolved_period_type,
        )
        price = float(r["base_fare"]) if price_concept == "base_fare" else float(r["price_used"] or 0.0)
        if price > 0:
            grouped[(int(r["cell_id"]), p_id)].append((int(r["obs_id"]), price))

    with conn:
        conn.execute(
            "DELETE FROM cell_price WHERE series_type = ? AND price_concept = ?",
            (series_type, price_concept),
        )
        cp_batch = []
        for (cell_id, p_id), items in sorted(grouped.items(), key=lambda x: (x[0][1], x[0][0])):
            obs_ids = [item[0] for item in items]
            log_prices = np.array([math.log(item[1]) for item in items], dtype=float)
            geom_mean = float(math.exp(float(np.mean(log_prices))))
            dispersion = float(np.std(log_prices, ddof=1)) if len(log_prices) > 1 else 0.0
            cp_batch.append(
                (
                    cell_id,
                    p_id,
                    series_type,
                    price_concept,
                    round(geom_mean, 4),
                    len(obs_ids),
                    round(dispersion, 6),
                    json.dumps(obs_ids),
                )
            )
        if cp_batch:
            conn.executemany(
                """
                INSERT INTO cell_price (
                    cell_id, period_id, series_type, price_concept,
                    geom_mean, obs_count, dispersion, valid_obs_ids_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                cp_batch,
            )
    return len(grouped)
