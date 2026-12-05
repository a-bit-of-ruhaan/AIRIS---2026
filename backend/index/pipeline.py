"""End-to-end materialisation pipeline: cell_price -> index_value, vintages, contributions, decomposition, divergence, digests."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from typing import Sequence

import numpy as np

from db.connection import PeriodType, get_period_type
from frame.horizons import HEADLINE_HORIZON, period_id_for_series
from index.elementary import compute_cell_prices
from index.estimators import (
    CellObs,
    SpliceMethod,
    bootstrap_geks_ci,
    compute_naive_index,
    compute_rolling_geks,
    compute_tpd_index,
    evaluate_coverage_grade,
)

DIVERGENCE_TOLERANCE = 0.75


def _load_period_cells(
    conn: sqlite3.Connection,
    *,
    series_type: str,
    price_concept: str,
    stratum_filter: str | None = None,
) -> tuple[list[str], dict[str, dict[int, CellObs]]]:
    query = """
        SELECT
            cp.cell_id,
            cp.period_id,
            cp.geom_mean,
            cp.obs_count,
            c.route_id,
            c.carrier,
            c.horizon_days,
            c.identity_method,
            r.stratum,
            r.ht_weight
        FROM cell_price cp
        INNER JOIN cell c ON c.cell_id = cp.cell_id
        INNER JOIN route r ON r.route_id = c.route_id
        WHERE cp.series_type = ? AND cp.price_concept = ?
    """
    params: list[object] = [series_type, price_concept]
    if stratum_filter and stratum_filter != "all":
        query += " AND r.stratum = ?"
        params.append(stratum_filter)

    rows = conn.execute(query, params).fetchall()
    period_cells: dict[str, dict[int, CellObs]] = defaultdict(dict)
    periods_set: set[str] = set()
    for r in rows:
        p_id = str(r["period_id"])
        periods_set.add(p_id)
        cid = int(r["cell_id"])
        period_cells[p_id][cid] = CellObs(
            cell_id=cid,
            route_id=str(r["route_id"]),
            stratum=str(r["stratum"]),
            carrier=str(r["carrier"]),
            horizon_days=int(r["horizon_days"]),
            identity_method=str(r["identity_method"]),
            geom_mean=float(r["geom_mean"]),
            obs_count=int(r["obs_count"]),
            ht_weight=float(r["ht_weight"]),
        )
    return sorted(periods_set), period_cells


def _load_period_raw_prices(
    conn: sqlite3.Connection,
    *,
    series_type: str,
    price_concept: str,
    horizon_filter: int | None,
    period_type: PeriodType,
) -> dict[str, list[float]]:
    from datetime import date

    query = """
        SELECT o.collection_date, o.departure_date, o.price_used, o.base_fare, c.horizon_days
        FROM observation o
        INNER JOIN cell c ON c.cell_id = o.cell_id
        WHERE o.is_valid = 1 AND o.is_duplicate = 0 AND o.is_outlier = 0 AND o.is_degraded_run = 0
    """
    params: list[object] = []
    if horizon_filter is not None:
        query += " AND c.horizon_days = ?"
        params.append(horizon_filter)
    rows = conn.execute(query, params).fetchall()
    out: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        p_id = period_id_for_series(
            date.fromisoformat(str(r["collection_date"])),
            date.fromisoformat(str(r["departure_date"])),
            "B" if series_type == "B" else "A",
            period_type,
        )
        price = float(r["base_fare"]) if price_concept == "base_fare" else float(r["price_used"] or 0.0)
        if price > 0:
            out[p_id].append(price)
    return out


def _record_vintage_if_changed(
    conn: sqlite3.Connection,
    *,
    index_id: str,
    series_id: str,
    level: str,
    entity_id: str,
    period_id: str,
    published_value: float,
    published_at: str,
    status: str,
    reason: str,
) -> None:
    last = conn.execute(
        """
        SELECT published_value, status FROM index_vintage
        WHERE series_id = ? AND level = ? AND entity_id = ? AND period_id = ?
        ORDER BY vintage_id DESC LIMIT 1
        """,
        (series_id, level, entity_id, period_id),
    ).fetchone()

    if last is not None:
        prev_val = float(last["published_value"])
        if abs(prev_val - published_value) < 1e-6 and str(last["status"]) == status:
            return
        previous_value: float | None = prev_val
    else:
        previous_value = None

    conn.execute(
        """
        INSERT INTO index_vintage (
            index_id, series_id, level, entity_id, period_id,
            previous_value, published_value, published_at, reason, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            index_id,
            series_id,
            level,
            entity_id,
            period_id,
            previous_value,
            published_value,
            published_at,
            reason,
            status,
        ),
    )


def _compute_group_subindex(
    ordered_periods: Sequence[str],
    period_cells: dict[str, dict[int, CellObs]],
    key_fn,
) -> dict[str, dict[str, float]]:
    """Compute GEKS sub-index series per route/carrier/horizon group."""
    groups = sorted({key_fn(c) for cells in period_cells.values() for c in cells.values()})
    result: dict[str, dict[str, float]] = {}
    for g in groups:
        filtered = {
            p: {cid: c for cid, c in cells.items() if key_fn(c) == g}
            for p, cells in period_cells.items()
        }
        result[g] = compute_rolling_geks(ordered_periods, filtered)
    return result


def compute_and_materialise_indexes(
    conn: sqlite3.Connection,
    *,
    series_types: Sequence[str] = ("A", "B"),
    now_iso: str | None = None,
) -> dict[str, int]:
    """Run Level 1 cell_price + Level 2 GEKS-Jevons/TPD/Naive + diagnostics into SQLite."""
    ts = now_iso or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    period_type = get_period_type(conn)
    total_written = 0

    for series_type in series_types:
        horizon_filter = HEADLINE_HORIZON if series_type == "A" else None
        for price_concept in ("all_inclusive", "base_fare"):
            compute_cell_prices(
                conn,
                series_type=series_type,
                price_concept=price_concept,
                horizon_filter=horizon_filter,
                period_type=period_type,
            )

        # Headline & Sensitivity configurations
        ordered_periods, period_cells = _load_period_cells(
            conn, series_type=series_type, price_concept="all_inclusive"
        )
        if not ordered_periods:
            continue

        raw_prices = _load_period_raw_prices(
            conn,
            series_type=series_type,
            price_concept="all_inclusive",
            horizon_filter=horizon_filter,
            period_type=period_type,
        )

        geks_mean = compute_rolling_geks(ordered_periods, period_cells, splice_method="mean_splice")
        geks_move = compute_rolling_geks(ordered_periods, period_cells, splice_method="movement_splice")
        geks_win = compute_rolling_geks(ordered_periods, period_cells, splice_method="window_splice")
        tpd_vals = compute_tpd_index(ordered_periods, period_cells)
        naive_vals = compute_naive_index(ordered_periods, raw_prices)

        # Base fare sensitivity
        base_periods, base_cells = _load_period_cells(
            conn, series_type=series_type, price_concept="base_fare"
        )
        geks_base_fare = compute_rolling_geks(base_periods, base_cells, splice_method="mean_splice")

        series_prefix = f"SER_{series_type}_{'H21' if series_type == 'A' else 'DEP'}"
        headline_sid = f"{series_prefix}_ALL_INCL"
        tpd_sid = f"{series_prefix}_TPD_ALL_INCL"
        naive_sid = f"{series_prefix}_NAIVE_ALL_INCL"
        base_sid = f"{series_prefix}_BASE_FARE"
        move_sid = f"{series_prefix}_MOVE_SPLICE"
        win_sid = f"{series_prefix}_WIN_SPLICE"

        with conn:
            # Clear stale derived rows for this series_type before re-materialising
            conn.execute(
                "DELETE FROM index_contribution WHERE series_id = ?",
                (headline_sid,),
            )
            conn.execute(
                "DELETE FROM index_decomposition WHERE series_id = ?",
                (headline_sid,),
            )
            if series_type == "A":
                conn.execute("DELETE FROM estimator_divergence WHERE level = 'national'")

            prev_period_cells: dict[int, CellObs] = {}
            for idx_i, p_id in enumerate(ordered_periods):
                cells_p = period_cells.get(p_id, {})
                if not cells_p or p_id not in geks_mean:
                    continue

                matched_obs = sum(c.obs_count for c in cells_p.values())
                contributing_cells = len(cells_p)
                thin_share = (
                    sum(1 for c in cells_p.values() if c.obs_count < 3) / contributing_cells
                    if contributing_cells
                    else 1.0
                )
                surrogate_share = (
                    sum(1 for c in cells_p.values() if c.identity_method == "surrogate") / contributing_cells
                    if contributing_cells
                    else 0.0
                )
                if idx_i == 0 or not prev_period_cells:
                    spliced_share = 0.0
                else:
                    unmatched = sum(1 for cid in cells_p if cid not in prev_period_cells)
                    spliced_share = unmatched / contributing_cells

                dispersion_rows = conn.execute(
                    """
                    SELECT dispersion FROM cell_price
                    WHERE period_id = ? AND series_type = ? AND price_concept = 'all_inclusive'
                    """,
                    (p_id, series_type),
                ).fetchall()
                avg_dispersion = (
                    round(float(np.mean([float(r["dispersion"]) for r in dispersion_rows])), 4)
                    if dispersion_rows
                    else 0.0
                )

                sources_rows = conn.execute(
                    """
                    SELECT DISTINCT c.source FROM cell_price cp
                    INNER JOIN cell c ON c.cell_id = cp.cell_id
                    WHERE cp.period_id = ? AND cp.series_type = ? AND cp.price_concept = 'all_inclusive'
                    ORDER BY c.source ASC
                    """,
                    (p_id, series_type),
                ).fetchall()
                contrib_sources = [str(r["source"]) for r in sources_rows]

                grade_res = evaluate_coverage_grade(
                    matched_obs=matched_obs,
                    contributing_cells=contributing_cells,
                    thin_cell_share=thin_share,
                    surrogate_share=surrogate_share,
                    spliced_share=spliced_share,
                )

                geks_val = geks_mean[p_id]
                ci_lo, ci_hi = bootstrap_geks_ci(
                    ordered_periods, period_cells, p_id, point_estimate=geks_val
                )

                # Latest period is provisional, second-to-latest is revised, older periods are final
                if idx_i == len(ordered_periods) - 1:
                    pub_status = "provisional"
                elif idx_i == len(ordered_periods) - 2:
                    pub_status = "revised"
                else:
                    pub_status = "final"

                geks_id = f"idx_{series_type}_geks_{p_id.replace('-', '')}"

                def upsert_index(
                    *,
                    index_id: str,
                    series_id: str,
                    estimator: str,
                    splice_method: str,
                    price_concept: str,
                    val: float,
                    status_val: str,
                ) -> None:
                    conn.execute(
                        """
                        INSERT INTO index_value (
                            index_id, series_id, series_type, estimator, splice_method,
                            price_concept, level, entity_id, period_id, value,
                            matched_obs, contributing_cells, thin_cell_share,
                            spliced_share, surrogate_share, dispersion,
                            ci_lower, ci_upper, contributing_sources_json,
                            coverage_grade, grade_reason, status, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 'national', 'IN', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(index_id) DO UPDATE SET
                            value = excluded.value,
                            matched_obs = excluded.matched_obs,
                            contributing_cells = excluded.contributing_cells,
                            thin_cell_share = excluded.thin_cell_share,
                            spliced_share = excluded.spliced_share,
                            surrogate_share = excluded.surrogate_share,
                            dispersion = excluded.dispersion,
                            ci_lower = excluded.ci_lower,
                            ci_upper = excluded.ci_upper,
                            contributing_sources_json = excluded.contributing_sources_json,
                            coverage_grade = excluded.coverage_grade,
                            grade_reason = excluded.grade_reason,
                            status = excluded.status,
                            updated_at = excluded.updated_at
                        """,
                        (
                            index_id,
                            series_id,
                            series_type,
                            estimator,
                            splice_method,
                            price_concept,
                            p_id,
                            val,
                            matched_obs,
                            contributing_cells,
                            round(thin_share, 4),
                            round(spliced_share, 4),
                            round(surrogate_share, 4),
                            avg_dispersion,
                            ci_lo,
                            ci_hi,
                            json.dumps(contrib_sources),
                            grade_res.overall_grade,
                            grade_res.grade_reason,
                            status_val,
                            ts,
                        ),
                    )

                upsert_index(
                    index_id=geks_id,
                    series_id=headline_sid,
                    estimator="geks_jevons",
                    splice_method="mean_splice",
                    price_concept="all_inclusive",
                    val=geks_val,
                    status_val=pub_status,
                )
                total_written += 1

                _record_vintage_if_changed(
                    conn,
                    index_id=geks_id,
                    series_id=headline_sid,
                    level="national",
                    entity_id="IN",
                    period_id=p_id,
                    published_value=geks_val,
                    published_at=ts,
                    status=pub_status,
                    reason=(
                        "Initial provisional release after collection close."
                        if pub_status == "provisional"
                        else (
                            "Rolling 13-period GEKS window re-spliced with updated links."
                            if pub_status == "revised"
                            else "Finalised after audit window close."
                        )
                    ),
                )

                if p_id in tpd_vals:
                    tpd_val = tpd_vals[p_id]
                    upsert_index(
                        index_id=f"idx_{series_type}_tpd_{p_id.replace('-', '')}",
                        series_id=tpd_sid,
                        estimator="tpd",
                        splice_method="none",
                        price_concept="all_inclusive",
                        val=tpd_val,
                        status_val=pub_status,
                    )
                    if series_type == "A":
                        abs_diff = round(abs(geks_val - tpd_val), 4)
                        rel_diff = round(abs_diff / max(tpd_val, 1e-6), 6)
                        flagged = 1 if abs_diff > DIVERGENCE_TOLERANCE else 0
                        conn.execute(
                            """
                            INSERT INTO estimator_divergence (
                                level, entity_id, period_id, geks_value, tpd_value,
                                abs_diff, rel_diff, tolerance, flagged
                            ) VALUES ('national', 'IN', ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(level, entity_id, period_id) DO UPDATE SET
                                geks_value = excluded.geks_value,
                                tpd_value = excluded.tpd_value,
                                abs_diff = excluded.abs_diff,
                                rel_diff = excluded.rel_diff,
                                tolerance = excluded.tolerance,
                                flagged = excluded.flagged
                            """,
                            (
                                p_id,
                                geks_val,
                                tpd_val,
                                abs_diff,
                                rel_diff,
                                DIVERGENCE_TOLERANCE,
                                flagged,
                            ),
                        )

                if p_id in naive_vals:
                    upsert_index(
                        index_id=f"idx_{series_type}_naive_{p_id.replace('-', '')}",
                        series_id=naive_sid,
                        estimator="naive_mean",
                        splice_method="none",
                        price_concept="all_inclusive",
                        val=naive_vals[p_id],
                        status_val=pub_status,
                    )

                if p_id in geks_base_fare:
                    upsert_index(
                        index_id=f"idx_{series_type}_base_{p_id.replace('-', '')}",
                        series_id=base_sid,
                        estimator="geks_jevons",
                        splice_method="mean_splice",
                        price_concept="base_fare",
                        val=geks_base_fare[p_id],
                        status_val=pub_status,
                    )

                if p_id in geks_move:
                    upsert_index(
                        index_id=f"idx_{series_type}_move_{p_id.replace('-', '')}",
                        series_id=move_sid,
                        estimator="geks_jevons",
                        splice_method="movement_splice",
                        price_concept="all_inclusive",
                        val=geks_move[p_id],
                        status_val=pub_status,
                    )

                if p_id in geks_win:
                    upsert_index(
                        index_id=f"idx_{series_type}_win_{p_id.replace('-', '')}",
                        series_id=win_sid,
                        estimator="geks_jevons",
                        splice_method="window_splice",
                        price_concept="all_inclusive",
                        val=geks_win[p_id],
                        status_val=pub_status,
                    )

                # Decomposition vs previous period
                if idx_i > 0:
                    prev_p = ordered_periods[idx_i - 1]
                    if prev_p in geks_mean and prev_p in naive_vals and p_id in naive_vals:
                        matched_log = math.log(geks_val / geks_mean[prev_p])
                        naive_log = math.log(naive_vals[p_id] / naive_vals[prev_p])
                        comp_eff = naive_log - matched_log
                        conn.execute(
                            """
                            INSERT INTO index_decomposition (
                                series_id, level, entity_id, period_id,
                                naive_log_rel, matched_log_rel, composition_effect
                            ) VALUES (?, 'national', 'IN', ?, ?, ?, ?)
                            ON CONFLICT(series_id, level, entity_id, period_id) DO UPDATE SET
                                naive_log_rel = excluded.naive_log_rel,
                                matched_log_rel = excluded.matched_log_rel,
                                composition_effect = excluded.composition_effect
                            """,
                            (
                                headline_sid,
                                p_id,
                                round(naive_log, 6),
                                round(matched_log, 6),
                                round(comp_eff, 6),
                            ),
                        )

                prev_period_cells = cells_p

            # Additive movement contributions by route, carrier, and horizon
            route_subs = _compute_group_subindex(ordered_periods, period_cells, lambda c: c.route_id)
            carrier_subs = _compute_group_subindex(ordered_periods, period_cells, lambda c: c.carrier)
            horizon_subs = _compute_group_subindex(
                ordered_periods, period_cells, lambda c: f"H{c.horizon_days}"
            )

            for dim_name, subs in (
                ("route", route_subs),
                ("carrier", carrier_subs),
                ("horizon", horizon_subs),
            ):
                for idx_i in range(1, len(ordered_periods)):
                    p_prev = ordered_periods[idx_i - 1]
                    p_curr = ordered_periods[idx_i]
                    if p_prev not in geks_mean or p_curr not in geks_mean:
                        continue
                    total_move = geks_mean[p_curr] - geks_mean[p_prev]
                    cells_curr = period_cells.get(p_curr, {})
                    raw_weights: dict[str, float] = {}
                    for cid, c in cells_curr.items():
                        g_key = (
                            c.route_id
                            if dim_name == "route"
                            else (c.carrier if dim_name == "carrier" else f"H{c.horizon_days}")
                        )
                        if g_key in subs and p_prev in subs[g_key] and p_curr in subs[g_key]:
                            raw_weights[g_key] = raw_weights.get(g_key, 0.0) + (
                                c.ht_weight if dim_name == "route" else c.obs_count * c.ht_weight
                            )
                    total_w = sum(raw_weights.values())
                    if total_w <= 0:
                        continue

                    raw_contribs: dict[str, float] = {}
                    for g_key, w in raw_weights.items():
                        norm_w = w / total_w
                        raw_contribs[g_key] = norm_w * (subs[g_key][p_curr] - subs[g_key][p_prev])

                    # Exact proportional reconciliation residual distribution so sum(contributions) == total_move
                    contrib_sum = sum(raw_contribs.values())
                    residual = total_move - contrib_sum
                    contrib_batch = []
                    for g_key, w in raw_weights.items():
                        norm_w = w / total_w
                        adj_contrib = raw_contribs[g_key] + residual * norm_w
                        contrib_batch.append(
                            (
                                headline_sid,
                                dim_name,
                                g_key,
                                p_curr,
                                round(norm_w, 6),
                                round(subs[g_key][p_prev], 4),
                                round(subs[g_key][p_curr], 4),
                                round(adj_contrib, 4),
                            )
                        )
                    if contrib_batch:
                        conn.executemany(
                            """
                            INSERT INTO index_contribution (
                                series_id, parent_level, parent_entity_id,
                                component_type, component_id, period_id,
                                weight, component_index_prev, component_index_curr, contribution
                            ) VALUES (?, 'national', 'IN', ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(series_id, parent_level, parent_entity_id, component_type, component_id, period_id) DO UPDATE SET
                                weight = excluded.weight,
                                component_index_prev = excluded.component_index_prev,
                                component_index_curr = excluded.component_index_curr,
                                contribution = excluded.contribution
                            """,
                            contrib_batch,
                        )

            # Deterministic SHA-256 table digests (compatible with both SQLite and PostgreSQL)
            digest_orders = {
                "cell_price": "period_id ASC, series_type ASC, price_concept ASC, cell_id ASC",
                "index_value": "index_id ASC",
                "index_contribution": "id ASC",
                "index_decomposition": "id ASC",
            }
            for tbl, order_clause in digest_orders.items():
                rows = conn.execute(f"SELECT * FROM {tbl} ORDER BY {order_clause}").fetchall()
                payload = json.dumps([dict(r) for r in rows], sort_keys=True)
                digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                conn.execute(
                    """
                    INSERT INTO output_digest (run_timestamp, table_name, row_count, sha256_hex)
                    VALUES (?, ?, ?, ?)
                    """,
                    (ts, tbl, len(rows), digest),
                )

    return {"index_values_written": total_written}
