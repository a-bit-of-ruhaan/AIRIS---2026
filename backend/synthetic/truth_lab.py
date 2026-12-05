"""Generate all 6 synthetic truth scenarios and evaluate GEKS-Jevons, TPD, and Naive Mean."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

import numpy as np

from collect.collector import RawQuoteRecord, append_raw_quotes, record_collection_run
from db.connection import assert_origin_compatible
from index.elementary import compute_cell_prices
from index.estimators import (
    CellObs,
    compute_naive_index,
    compute_rolling_geks,
    compute_tpd_index,
)
from normalise.parser import normalise_raw_quotes

ScenarioId = Literal[
    "steady_trend",
    "festival_spike",
    "heavy_mix_shift",
    "missing_days",
    "route_entry_exit",
    "outlier_burst",
]

SCENARIOS: tuple[ScenarioId, ...] = (
    "steady_trend",
    "festival_spike",
    "heavy_mix_shift",
    "missing_days",
    "route_entry_exit",
    "outlier_burst",
)


def _true_factor(scenario: ScenarioId, day_idx: int) -> float:
    if scenario == "steady_trend":
        return (1.004) ** day_idx
    if scenario == "festival_spike":
        curve = [1.0, 1.005, 1.021, 1.084, 1.162, 1.185, 1.13, 1.048, 1.016, 1.012]
        return curve[day_idx]
    if scenario == "heavy_mix_shift":
        return 1.0
    if scenario == "missing_days":
        curve = [1.0, 1.008, 1.017, 1.024, 1.031, 1.039, 1.046, 1.051, 1.055, 1.059]
        return curve[day_idx]
    if scenario == "route_entry_exit":
        return 1.0 + 0.003 * day_idx
    # outlier_burst
    return 1.0 + 0.002 * day_idx


def run_synthetic_truth_lab(
    conn: sqlite3.Connection,
    *,
    start_date: date = date(2026, 11, 1),
    n_days: int = 10,
) -> list[dict[str, object]]:
    """Populate synthetic.db with 6 controlled scenarios, run estimators, and store metrics."""
    assert_origin_compatible(conn, "synthetic")
    ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    routes = conn.execute(
        "SELECT route_id, origin, destination, stratum, ht_weight FROM route ORDER BY route_id ASC LIMIT 12"
    ).fetchall()
    if len(routes) < 6:
        raise RuntimeError("Synthetic database requires seeded routes in 'route' table.")

    results: list[dict[str, object]] = []
    scenario_specs: list[tuple[ScenarioId, list[str], dict[str, float]]] = []

    with conn:
        conn.execute("DELETE FROM synthetic_check")
        conn.execute("DELETE FROM index_value WHERE level = 'synthetic_scenario'")

    for s_idx, scenario in enumerate(SCENARIOS):
        scenario_start = start_date + timedelta(days=s_idx * 30)
        run_id = f"run_synth_{scenario}"
        scenario_routes = list(routes)

        quotes: list[RawQuoteRecord] = []
        true_path: dict[str, float] = {}
        period_ids: list[str] = []

        for day_i in range(n_days):
            col_date = scenario_start + timedelta(days=day_i)
            p_id = col_date.isoformat()
            period_ids.append(p_id)
            factor = _true_factor(scenario, day_i)
            true_path[p_id] = round(100.0 * factor, 4)

            if scenario == "missing_days" and day_i in (4, 5):
                continue

            for r_i, r in enumerate(scenario_routes):
                if scenario == "route_entry_exit":
                    if r_i >= 8 and day_i < 3:
                        continue
                    if r_i >= 10 and day_i >= 7:
                        continue

                base_route_fare = 3800.0 + (r_i * 420.0)
                if scenario == "route_entry_exit" and r_i >= 8:
                    base_route_fare = 11500.0

                for bucket, mult, carrier in (("L14SAVER", 1.0, "6E"), ("Y21IN", 1.85, "AI")):
                    if scenario == "heavy_mix_shift" and bucket == "L14SAVER" and 2 <= day_i <= 7:
                        continue
                    if scenario == "festival_spike" and bucket == "L14SAVER" and day_i in (4, 5):
                        continue

                    n_obs = 4 if (scenario == "outlier_burst" and day_i in (4, 5)) else 2
                    for q_i in range(n_obs):
                        fare = base_route_fare * mult * factor
                        if scenario == "outlier_burst" and day_i in (4, 5) and q_i == n_obs - 1 and r_i % 2 == 0:
                            fare *= 4.8
                        dep_date = col_date + timedelta(days=21)
                        raw_obj = {
                            "source": "synthetic_generator",
                            "scenario": scenario,
                            "carrier": carrier,
                            "cabin": "Economy",
                            "fare_basis": bucket,
                            "rbd": "L" if bucket == "L14SAVER" else "Y",
                            "origin": str(r["origin"]),
                            "destination": str(r["destination"]),
                            "collection_date": p_id,
                            "departure_date": dep_date.isoformat(),
                            "horizon_days": 21,
                            "base_fare": round(fare * 0.84, 2),
                            "taxes": round(fare * 0.16, 2),
                            "total_fare": round(fare, 2),
                            "sample_seq": q_i,
                        }
                        quotes.append(
                            RawQuoteRecord(
                                source="synthetic_generator",
                                collected_at=f"{p_id}T06:00:0{q_i}Z",
                                collection_date=p_id,
                                origin=str(r["origin"]),
                                destination=str(r["destination"]),
                                departure_date=dep_date.isoformat(),
                                horizon_days=21,
                                raw_json=raw_obj,
                                parsed_fields_json={
                                    "carrier": carrier,
                                    "cabin": "Economy",
                                    "fare_basis": bucket,
                                    "rbd": "L" if bucket == "L14SAVER" else "Y",
                                    "identity_method": "fare_basis",
                                    "base_fare": round(fare * 0.84, 2),
                                    "taxes": round(fare * 0.16, 2),
                                    "total_fare": round(fare, 2),
                                },
                            )
                        )

        with conn:
            existing = conn.execute("SELECT 1 FROM collection_run WHERE run_id = ?", (run_id,)).fetchone()
            effective_run_id = f"{run_id}_{ts.replace(':', '').replace('-', '')}" if existing else run_id
            record_collection_run(
                conn,
                run_id=effective_run_id,
                source="synthetic_generator",
                started_at=ts,
                ended_at=ts,
                queries_sent=len(quotes),
                quotes_captured=len(quotes),
                expected_min=1,
                expected_max=max(len(quotes) * 2, 100),
                status="ok",
                canary_result=f"PASS ({len(quotes)} synthetic quotes)",
            )
            append_raw_quotes(conn, run_id=effective_run_id, quotes=quotes, payload_origin="synthetic")

        scenario_specs.append((scenario, period_ids, true_path))

    # Normalise and compute elementary cell prices once across all 6 isolated date windows
    normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive", period_type="daily")
    compute_cell_prices(conn, series_type="A", price_concept="all_inclusive", horizon_filter=21, period_type="daily")

    for scenario, period_ids, true_path in scenario_specs:

        # Load scenario period cells from DB
        p_placeholders = ",".join("?" for _ in period_ids)
        rows = conn.execute(
            f"""
            SELECT cp.cell_id, cp.period_id, cp.geom_mean, cp.obs_count,
                   c.route_id, c.carrier, c.horizon_days, c.identity_method,
                   r.stratum, r.ht_weight
            FROM cell_price cp
            INNER JOIN cell c ON c.cell_id = cp.cell_id
            INNER JOIN route r ON r.route_id = c.route_id
            WHERE cp.series_type = 'A' AND cp.price_concept = 'all_inclusive'
              AND cp.period_id IN ({p_placeholders})
            """,
            period_ids,
        ).fetchall()

        period_cells: dict[str, dict[int, CellObs]] = {p: {} for p in period_ids}
        for r in rows:
            period_cells[str(r["period_id"])][int(r["cell_id"])] = CellObs(
                cell_id=int(r["cell_id"]),
                route_id=str(r["route_id"]),
                stratum=str(r["stratum"]),
                carrier=str(r["carrier"]),
                horizon_days=int(r["horizon_days"]),
                identity_method=str(r["identity_method"]),
                geom_mean=float(r["geom_mean"]),
                obs_count=int(r["obs_count"]),
                ht_weight=float(r["ht_weight"]),
            )

        raw_obs_rows = conn.execute(
            f"""
            SELECT period_id, price_used FROM observation
            WHERE is_valid = 1 AND is_duplicate = 0 AND is_outlier = 0 AND period_id IN ({p_placeholders})
            """,
            period_ids,
        ).fetchall()
        period_raw_prices: dict[str, list[float]] = {p: [] for p in period_ids}
        for r in raw_obs_rows:
            if r["price_used"] is not None:
                period_raw_prices[str(r["period_id"])].append(float(r["price_used"]))

        geks_map = compute_rolling_geks(period_ids, period_cells)
        tpd_map = compute_tpd_index(period_ids, period_cells)
        naive_map = compute_naive_index(period_ids, period_raw_prices)

        def eval_metrics(est_name: str, est_map: dict[str, float]) -> dict[str, object]:
            eval_periods = [p for p in period_ids if p in est_map]
            errors = [est_map[p] - true_path[p] for p in eval_periods]
            abs_errors = [abs(e) for e in errors]
            mae = round(float(np.mean(abs_errors)), 4) if abs_errors else 0.0
            rmse = round(float(math.sqrt(np.mean([e * e for e in errors]))), 4) if errors else 0.0
            max_abs = round(max(abs_errors), 4) if abs_errors else 0.0
            drift = round(errors[-1], 4) if errors else 0.0
            recovered = (mae < 1.0) and (max_abs < 2.0)
            return {
                "estimator": est_name,
                "mae": mae,
                "rmse": rmse,
                "max_abs_error": max_abs,
                "drift_error": drift,
                "recovered_truth": recovered,
            }

        metrics = [
            eval_metrics("geks_jevons", geks_map),
            eval_metrics("tpd", tpd_map),
            eval_metrics("naive_mean", naive_map),
        ]

        with conn:
            for m in metrics:
                conn.execute(
                    """
                    INSERT INTO synthetic_check (
                        run_timestamp, scenario, estimator,
                        mae, rmse, max_abs_error, drift_error, recovered_truth
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ts,
                        scenario,
                        m["estimator"],
                        m["mae"],
                        m["rmse"],
                        m["max_abs_error"],
                        m["drift_error"],
                        1 if m["recovered_truth"] else 0,
                    ),
                )
            idx_batch: list[tuple[Any, ...]] = []
            for d_i, p_id in enumerate(period_ids):
                day_label = f"D{d_i + 1:02d}"
                for est_key, val in (
                    ("true_index", true_path[p_id]),
                    ("geks_jevons", geks_map.get(p_id)),
                    ("tpd", tpd_map.get(p_id)),
                    ("naive_mean", naive_map.get(p_id)),
                ):
                    if val is None:
                        continue
                    idx_batch.append(
                        (
                            f"synth_{scenario}_{est_key}_{day_label}",
                            f"SYNTH_{scenario}_{est_key}",
                            est_key,
                            scenario,
                            day_label,
                            val,
                            f"Synthetic scenario {scenario} day {day_label}",
                            ts,
                        )
                    )
            if idx_batch:
                conn.executemany(
                    """
                    INSERT INTO index_value (
                        index_id, series_id, series_type, estimator, splice_method,
                        price_concept, level, entity_id, period_id, value,
                        matched_obs, contributing_cells, thin_cell_share,
                        spliced_share, surrogate_share, dispersion,
                        ci_lower, ci_upper, contributing_sources_json,
                        coverage_grade, grade_reason, status, updated_at
                    ) VALUES (?, ?, 'A', ?, 'mean_splice', 'all_inclusive', 'synthetic_scenario', ?, ?, ?,
                              0, 0, 0.0, 0.0, 0.0, 0.0, NULL, NULL, '["synthetic_generator"]',
                              'A', ?, 'final', ?)
                    ON CONFLICT(index_id) DO UPDATE SET
                        value = excluded.value,
                        grade_reason = excluded.grade_reason,
                        updated_at = excluded.updated_at
                    """,
                    idx_batch,
                )

        results.append(
            {
                "scenario": scenario,
                "metrics": metrics,
                "periods_evaluated": len(geks_map),
            }
        )

    return results
