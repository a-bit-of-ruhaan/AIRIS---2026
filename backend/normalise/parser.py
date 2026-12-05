"""Pure-function normalisation from raw_quote into cell and observation tables."""

from __future__ import annotations

import json
import math
import sqlite3
from collections import defaultdict
from datetime import date
from statistics import median
from typing import Any

from db.connection import PeriodType, get_period_type
from frame.horizons import period_id_for_series

MAD_Z_THRESHOLD = 3.5
MAD_CONSISTENCY_SCALE = 1.4826


def resolve_product_identity(parsed: dict[str, Any]) -> tuple[str, str]:
    """Resolve canonical (product_identity, identity_method) in strict fare_basis -> rbd -> surrogate order."""
    fare_basis = parsed.get("fare_basis")
    if isinstance(fare_basis, str) and fare_basis.strip():
        return (fare_basis.strip(), "fare_basis")

    rbd = parsed.get("rbd")
    if isinstance(rbd, str) and rbd.strip():
        return (f"RBD:{rbd.strip()}", "rbd")

    window = str(parsed.get("departure_window") or "ANY").strip()
    nonstop_tag = "NONSTOP" if parsed.get("nonstop", True) else "CONN"
    return (f"SURR:{window}_{nonstop_tag}", "surrogate")


def _get_or_create_cell(
    conn: sqlite3.Connection,
    *,
    route_id: str,
    carrier: str,
    cabin: str,
    product_identity: str,
    identity_method: str,
    horizon_days: int,
    source: str,
) -> int:
    row = conn.execute(
        """
        SELECT cell_id FROM cell
        WHERE route_id = ? AND carrier = ? AND cabin = ?
          AND product_identity = ? AND horizon_days = ? AND source = ?
        """,
        (route_id, carrier, cabin, product_identity, horizon_days, source),
    ).fetchone()
    if row is not None:
        return int(row["cell_id"])

    cur = conn.execute(
        """
        INSERT INTO cell (
            route_id, carrier, cabin, product_identity,
            identity_method, horizon_days, source
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (route_id, carrier, cabin, product_identity, identity_method, horizon_days, source),
    )
    return int(cur.lastrowid)


def normalise_raw_quotes(
    conn: sqlite3.Connection,
    *,
    series_type: str = "A",
    price_concept: str = "all_inclusive",
    period_type: PeriodType | None = None,
) -> dict[str, int]:
    """Recompute observation rows deterministically from immutable raw_quote records."""
    resolved_period_type = period_type or get_period_type(conn)

    routes = {
        (str(r["origin"]), str(r["destination"])): str(r["route_id"])
        for r in conn.execute("SELECT route_id, origin, destination FROM route").fetchall()
    }

    raw_rows = conn.execute(
        """
        SELECT
            rq.raw_id,
            rq.run_id,
            rq.source,
            rq.collection_date,
            rq.origin,
            rq.destination,
            rq.departure_date,
            rq.horizon_days,
            rq.parsed_fields_json,
            cr.status AS run_status
        FROM raw_quote rq
        INNER JOIN collection_run cr ON cr.run_id = rq.run_id
        ORDER BY rq.raw_id ASC
        """
    ).fetchall()

    seen_dedup_keys: set[tuple[int, str, str, str]] = set()
    staged: list[dict[str, Any]] = []
    mad_groups: dict[tuple[str, str, int, str], list[float]] = defaultdict(list)

    # Preload cell cache in 1 query and batch-insert any missing cells
    cell_cache: dict[tuple[str, str, str, str, int, str], int] = {
        (
            str(c["route_id"]),
            str(c["carrier"]),
            str(c["cabin"]),
            str(c["product_identity"]),
            int(c["horizon_days"]),
            str(c["source"]),
        ): int(c["cell_id"])
        for c in conn.execute(
            "SELECT cell_id, route_id, carrier, cabin, product_identity, horizon_days, source FROM cell"
        ).fetchall()
    }

    parsed_rows: list[tuple[Any, str, str, str, str, str, dict[str, Any]]] = []
    missing_cells: dict[tuple[str, str, str, str, int, str], str] = {}
    for r in raw_rows:
        route_id = routes.get((str(r["origin"]), str(r["destination"])))
        if route_id is None:
            continue
        parsed = json.loads(str(r["parsed_fields_json"]))
        carrier = str(parsed.get("carrier") or "UNK")
        cabin = str(parsed.get("cabin") or "Economy")
        product_identity, identity_method = resolve_product_identity(parsed)
        c_key = (route_id, carrier, cabin, product_identity, int(r["horizon_days"]), str(r["source"]))
        if c_key not in cell_cache and c_key not in missing_cells:
            missing_cells[c_key] = identity_method
        parsed_rows.append((r, route_id, carrier, cabin, product_identity, identity_method, parsed))

    with conn:
        if missing_cells:
            conn.executemany(
                """
                INSERT INTO cell (
                    route_id, carrier, cabin, product_identity,
                    identity_method, horizon_days, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(route_id, carrier, cabin, product_identity, horizon_days, source) DO NOTHING
                """,
                [
                    (k[0], k[1], k[2], k[3], id_method, k[4], k[5])
                    for k, id_method in missing_cells.items()
                ],
            )
            cell_cache = {
                (
                    str(c["route_id"]),
                    str(c["carrier"]),
                    str(c["cabin"]),
                    str(c["product_identity"]),
                    int(c["horizon_days"]),
                    str(c["source"]),
                ): int(c["cell_id"])
                for c in conn.execute(
                    "SELECT cell_id, route_id, carrier, cabin, product_identity, horizon_days, source FROM cell"
                ).fetchall()
            }

        conn.execute("DELETE FROM observation")

        for r, route_id, carrier, cabin, product_identity, _id_method, parsed in parsed_rows:
            cell_id = cell_cache[(route_id, carrier, cabin, product_identity, int(r["horizon_days"]), str(r["source"]))]

            col_date = date.fromisoformat(str(r["collection_date"]))
            dep_date = date.fromisoformat(str(r["departure_date"]))
            period_id = period_id_for_series(
                col_date,
                dep_date,
                "B" if series_type == "B" else "A",
                resolved_period_type,
            )

            base_fare = float(parsed.get("base_fare") or 0.0)
            taxes = float(parsed.get("taxes") or 0.0)
            total_fare = float(parsed.get("total_fare") or (base_fare + taxes))
            price_used = base_fare if price_concept == "base_fare" else total_fare
            is_degraded = 1 if str(r["run_status"]) in ("degraded", "blocked", "failed") else 0

            dedup_key = (cell_id, str(r["collection_date"]), str(r["departure_date"]), str(r["run_id"]))
            is_duplicate = 1 if dedup_key in seen_dedup_keys else 0
            seen_dedup_keys.add(dedup_key)

            valid_price = price_used > 0.0 and base_fare >= 0.0
            rejection_reason: str | None = None
            is_valid = 1

            if is_degraded:
                is_valid = 0
                rejection_reason = "degraded_collection_run_excluded"
            elif is_duplicate:
                is_valid = 0
                rejection_reason = "duplicate_quote_within_run"
            elif not valid_price:
                is_valid = 0
                rejection_reason = "non_positive_fare"

            log_p = math.log(price_used) if price_used > 0 else None
            if is_valid and log_p is not None:
                mad_groups[(route_id, cabin, int(r["horizon_days"]), period_id)].append(log_p)

            staged.append(
                {
                    "raw_id": int(r["raw_id"]),
                    "cell_id": cell_id,
                    "route_id": route_id,
                    "cabin": cabin,
                    "horizon_days": int(r["horizon_days"]),
                    "collection_date": str(r["collection_date"]),
                    "period_id": period_id,
                    "departure_date": str(r["departure_date"]),
                    "price_used": price_used if price_used > 0 else None,
                    "base_fare": base_fare,
                    "taxes": taxes,
                    "is_valid": is_valid,
                    "rejection_reason": rejection_reason,
                    "is_duplicate": is_duplicate,
                    "is_degraded_run": is_degraded,
                    "log_p": log_p,
                }
            )

        # Compute robust MAD statistics per (route, cabin, horizon, period)
        group_stats: dict[tuple[str, str, int, str], tuple[float, float]] = {}
        for g_key, log_vals in mad_groups.items():
            if len(log_vals) < 3:
                continue
            med = float(median(log_vals))
            abs_devs = [abs(x - med) for x in log_vals]
            mad = float(median(abs_devs))
            scale = MAD_CONSISTENCY_SCALE * mad
            # When identical normal fares give MAD=0, use a conservative 0.08 log-unit floor (~8% spread)
            group_stats[g_key] = (med, max(scale, 0.08))

        valid_count = 0
        outlier_count = 0
        duplicate_count = 0
        degraded_count = 0

        obs_batch: list[tuple[Any, ...]] = []
        for row in staged:
            is_outlier = 0
            outlier_z = 0.0
            is_valid = int(row["is_valid"])
            rejection_reason = row["rejection_reason"]

            if row["log_p"] is not None and is_valid == 1:
                g_key = (row["route_id"], row["cabin"], row["horizon_days"], row["period_id"])
                if g_key in group_stats:
                    med, scale = group_stats[g_key]
                    outlier_z = round(abs(float(row["log_p"]) - med) / scale, 3)
                    if outlier_z > MAD_Z_THRESHOLD:
                        is_outlier = 1
                        is_valid = 0
                        rejection_reason = "mad_outlier_z_gt_3.5"

            if is_valid == 1:
                valid_count += 1
            if is_outlier == 1:
                outlier_count += 1
            if row["is_duplicate"] == 1:
                duplicate_count += 1
            if row["is_degraded_run"] == 1:
                degraded_count += 1

            obs_batch.append(
                (
                    row["raw_id"],
                    row["cell_id"],
                    row["collection_date"],
                    row["period_id"],
                    row["departure_date"],
                    row["price_used"],
                    row["base_fare"],
                    row["taxes"],
                    is_valid,
                    rejection_reason,
                    row["is_duplicate"],
                    is_outlier,
                    outlier_z,
                    row["is_degraded_run"],
                )
            )

        if obs_batch:
            conn.executemany(
                """
                INSERT INTO observation (
                    raw_id, cell_id, collection_date, period_id, departure_date,
                    price_used, base_fare, taxes, is_valid, rejection_reason,
                    is_duplicate, is_outlier, outlier_z, is_degraded_run
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                obs_batch,
            )

    return {
        "total_raw": len(staged),
        "valid_obs": valid_count,
        "outliers_flagged": outlier_count,
        "duplicates_flagged": duplicate_count,
        "degraded_excluded": degraded_count,
    }
