"""FastAPI statistical API server + offline static SPA mount for frontend/dist."""

from __future__ import annotations

import csv
import io
import json
import math
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from db.connection import (
    DEFAULT_REAL_DB,
    DEFAULT_SYNTHETIC_DB,
    PROJECT_ROOT,
    DataOriginError,
    DatabaseConnection,
    database_is_initialised,
    get_period_type,
    get_postgres_url,
    get_ro_connection,
    is_postgres_dsn,
    validate_data_origin,
)
from frame.horizons import HEADLINE_HORIZON
from index.estimators import (
    CellObs,
    compute_naive_index,
    compute_rolling_geks,
    compute_tpd_index,
    evaluate_coverage_grade,
)

DEFAULT_DIST_DIR = PROJECT_ROOT.parent / "frontend" / "dist"


def _load_dotenv_if_present() -> None:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k:
            os.environ.setdefault(k, v)


_load_dotenv_if_present()


def _real_db_target() -> Path | str:
    env = os.environ.get("AIRIS_REAL_DB")
    if env:
        return env if is_postgres_dsn(env) else Path(env)
    pg = get_postgres_url()
    return pg if pg else DEFAULT_REAL_DB


def _synthetic_db_target() -> Path | str:
    env = os.environ.get("AIRIS_SYNTHETIC_DB")
    if env:
        return env if is_postgres_dsn(env) else Path(env)
    pg = get_postgres_url()
    return pg if pg else DEFAULT_SYNTHETIC_DB


def _dist_dir() -> Path:
    env = os.environ.get("AIRIS_UI_DIST")
    return Path(env) if env else DEFAULT_DIST_DIR


def _build_methodology(
    conn: DatabaseConnection,
    *,
    data_origin: Literal["real", "synthetic"],
    formula: str,
    caveats: list[str] | None = None,
) -> dict[str, Any]:
    prov_rows = conn.execute("SELECT DISTINCT weight_provenance FROM route").fetchall()
    provs = {str(r["weight_provenance"]) for r in prov_rows}
    weight_prov: Literal["DGCA", "illustrative"] = "DGCA" if provs == {"DGCA"} else "illustrative"
    return {
        "formula": formula,
        "level1_formula": "I_{c,t} = exp((1 / n_{c,t}) * sum_{i in c,t} ln(p_i))",
        "level2_formula": "GEKS_t = prod_{k in W_t} (J_{k,t} / J_{k,t-1})^{1 / |W_t|} (13-period Mean Splice)",
        "tpd_formula": "ln(p_{c,t}) = alpha_c + delta_t + eps_{c,t} via weighted least squares",
        "aggregation_formula": "I_t = sum_{r in R_t} w_r * I_{r,t}, where w_r = (1 / pi_r) / sum_k (1 / pi_k)",
        "outlier_rule": "Robust MAD filter per (route, cabin, horizon, period): |ln(p) - med| / (1.4826 * MAD) > 3.5",
        "weights": "Stratified systematic PPS Horvitz-Thompson route weights across metro_trunk, metro_tier2, thin_regional",
        "weight_provenance": weight_prov,
        "data_origin": data_origin,
        "proxies_used": [
            "Illustrative route size_measure values (non-DGCA) pending official DGCA passenger/ASKM matrix",
            "Equal elementary cell weights within (route, cabin) where fare-class revenue shares are unavailable",
            "TPD cell observation-count regression weights",
            "Surrogate product identity fallback when fare_basis and RBD are absent",
        ],
        "caveats": caveats
        or [
            "Missing periods and degraded canary runs are left unbridged (null gaps) and never interpolated.",
            "Weights remain illustrative until official DGCA route traffic data is supplied.",
        ],
        "splice_method": "mean_splice",
        "window_length": 13,
    }


def _open_real_ro() -> DatabaseConnection:
    target = _real_db_target()
    if isinstance(target, Path) and not target.exists():
        raise HTTPException(
            status_code=503,
            detail=f"Real database not initialised at {target}. Run `python cli.py bootstrap`.",
        )
    try:
        return get_ro_connection(target, expected_origin="real")
    except (DataOriginError, FileNotFoundError, Exception) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Real database unavailable ({exc}). Run `python cli.py bootstrap`.",
        ) from exc


def _open_synthetic_ro() -> DatabaseConnection:
    target = _synthetic_db_target()
    if isinstance(target, Path) and not target.exists():
        raise HTTPException(
            status_code=503,
            detail=f"Synthetic database not initialised at {target}. Run `python cli.py bootstrap`.",
        )
    try:
        return get_ro_connection(target, expected_origin="synthetic")
    except (DataOriginError, FileNotFoundError, Exception) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Synthetic database unavailable ({exc}). Run `python cli.py bootstrap`.",
        ) from exc


def _enumerate_weekly_gaps(periods: list[str]) -> list[str]:
    """Expand consecutive ISO weekly period IDs between min and max to surface missing gap weeks."""
    if len(periods) < 2:
        return periods
    try:
        start_d = date.fromisoformat(f"{periods[0]}-1")
        end_d = date.fromisoformat(f"{periods[-1]}-1")
    except ValueError:
        return periods
    out: list[str] = []
    cur = start_d
    while cur <= end_d:
        iso = cur.isocalendar()
        out.append(f"{iso.year:04d}-W{iso.week:02d}")
        cur += timedelta(days=7)
    return out


def create_app() -> FastAPI:
    """Create and configure the SIH26056 FastAPI application."""
    app = FastAPI(
        title="SIH26056 - Real-Time Airfare Price Index for India (MoSPI)",
        version="0.1.0",
        description="Official statistical bulletin and lineage audit API.",
    )

    raw_cors = os.environ.get("AIRIS_CORS_ORIGINS", "*").strip()
    cors_origins = [o.strip() for o in raw_cors.split(",") if o.strip()] or ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        real_target = _real_db_target()
        synth_target = _synthetic_db_target()
        return {
            "status": "ok",
            "db_backend": "postgres" if is_postgres_dsn(real_target) else "sqlite",
            "real_db_exists": database_is_initialised(real_target, "real"),
            "synthetic_db_exists": database_is_initialised(synth_target, "synthetic"),
            "ui_dist_exists": (_dist_dir() / "index.html").exists(),
        }

    @app.get("/index")
    def get_index_series(
        series_type: Literal["A", "B"] = "A",
        horizon_days: int | None = None,
        stratum: Literal["all", "metro_trunk", "metro_tier2", "thin_regional"] = "all",
    ) -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            origin = validate_data_origin(conn, "real")
            period_type = get_period_type(conn)
            effective_horizon = HEADLINE_HORIZON if (series_type == "A" and horizon_days is None) else horizon_days

            if stratum == "all":
                geks_rows = conn.execute(
                    """
                    SELECT * FROM index_value
                    WHERE series_type = ? AND estimator = 'geks_jevons'
                      AND splice_method = 'mean_splice' AND price_concept = 'all_inclusive'
                      AND level = 'national'
                    ORDER BY period_id ASC
                    """,
                    (series_type,),
                ).fetchall()
                tpd_rows = {
                    str(r["period_id"]): r
                    for r in conn.execute(
                        """
                        SELECT index_id, period_id, value FROM index_value
                        WHERE series_type = ? AND estimator = 'tpd'
                          AND price_concept = 'all_inclusive' AND level = 'national'
                        """,
                        (series_type,),
                    ).fetchall()
                }
                naive_rows = {
                    str(r["period_id"]): float(r["value"])
                    for r in conn.execute(
                        """
                        SELECT period_id, value FROM index_value
                        WHERE series_type = ? AND estimator = 'naive_mean'
                          AND price_concept = 'all_inclusive' AND level = 'national'
                        """,
                        (series_type,),
                    ).fetchall()
                }
                by_period = {str(r["period_id"]): dict(r) for r in geks_rows}
            else:
                # Recompute on-the-fly for selected stratum from cell_price (read-only)
                cp_rows = conn.execute(
                    """
                    SELECT cp.cell_id, cp.period_id, cp.geom_mean, cp.obs_count,
                           c.route_id, c.carrier, c.horizon_days, c.identity_method,
                           r.stratum, r.ht_weight
                    FROM cell_price cp
                    INNER JOIN cell c ON c.cell_id = cp.cell_id
                    INNER JOIN route r ON r.route_id = c.route_id
                    WHERE cp.series_type = ? AND cp.price_concept = 'all_inclusive' AND r.stratum = ?
                    """,
                    (series_type, stratum),
                ).fetchall()
                p_cells: dict[str, dict[int, CellObs]] = {}
                p_raw: dict[str, list[float]] = {}
                for r in cp_rows:
                    p_id = str(r["period_id"])
                    p_cells.setdefault(p_id, {})[int(r["cell_id"])] = CellObs(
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
                    p_raw.setdefault(p_id, []).append(float(r["geom_mean"]))
                ordered = sorted(p_cells.keys())
                geks_s = compute_rolling_geks(ordered, p_cells)
                tpd_s = compute_tpd_index(ordered, p_cells)
                naive_s = compute_naive_index(ordered, p_raw)
                by_period = {}
                tpd_rows = {}
                naive_rows = naive_s
                for idx_i, p_id in enumerate(ordered):
                    cells_p = p_cells[p_id]
                    obs_n = sum(c.obs_count for c in cells_p.values())
                    c_n = len(cells_p)
                    thin_sh = sum(1 for c in cells_p.values() if c.obs_count < 3) / max(c_n, 1)
                    surr_sh = sum(1 for c in cells_p.values() if c.identity_method == "surrogate") / max(c_n, 1)
                    gr = evaluate_coverage_grade(
                        matched_obs=obs_n,
                        contributing_cells=c_n,
                        thin_cell_share=thin_sh,
                        surrogate_share=surr_sh,
                        spliced_share=0.0,
                    )
                    by_period[p_id] = {
                        "index_id": f"idx_{series_type}_{stratum}_{p_id.replace('-', '')}",
                        "series_id": f"SER_{series_type}_{stratum}",
                        "series_type": series_type,
                        "estimator": "geks_jevons",
                        "splice_method": "mean_splice",
                        "price_concept": "all_inclusive",
                        "level": "stratum",
                        "entity_id": stratum,
                        "period_id": p_id,
                        "value": geks_s.get(p_id),
                        "matched_obs": obs_n,
                        "contributing_cells": c_n,
                        "thin_cell_share": round(thin_sh, 4),
                        "spliced_share": 0.0,
                        "surrogate_share": round(surr_sh, 4),
                        "dispersion": 0.0,
                        "ci_lower": None,
                        "ci_upper": None,
                        "contributing_sources_json": "[]",
                        "coverage_grade": gr.overall_grade,
                        "grade_reason": gr.grade_reason,
                        "status": "provisional" if idx_i == len(ordered) - 1 else "final",
                        "updated_at": "",
                    }
                    if p_id in tpd_s:
                        tpd_rows[p_id] = {"index_id": None, "value": tpd_s[p_id]}

            # Detect degraded collection runs mapped to weekly period IDs
            degraded_runs_by_period: dict[str, str] = {}
            for dr in conn.execute(
                "SELECT run_id, started_at, canary_result FROM collection_run WHERE status = 'degraded'"
            ).fetchall():
                try:
                    d = date.fromisoformat(str(dr["started_at"])[:10])
                    iso = d.isocalendar()
                    p_key = f"{iso.year:04d}-W{iso.week:02d}" if period_type == "weekly" else d.isoformat()
                    degraded_runs_by_period[p_key] = f"Degraded run {dr['run_id']} excluded ({dr['canary_result']})"
                except ValueError:
                    continue

            raw_periods = sorted(set(by_period.keys()) | (set(degraded_runs_by_period.keys()) if series_type == "A" else set()))
            timeline = _enumerate_weekly_gaps(raw_periods) if (period_type == "weekly" and series_type == "A") else raw_periods

            series_points: list[dict[str, Any]] = []
            latest_index_id: str | None = None
            base_period = timeline[0] if timeline else ""

            for p_id in timeline:
                row = by_period.get(p_id)
                if row is None:
                    is_deg = p_id in degraded_runs_by_period
                    series_points.append(
                        {
                            "index_id": None,
                            "series_id": f"SER_{series_type}_H21_ALL_INCL",
                            "series_type": series_type,
                            "estimator": "geks_jevons",
                            "splice_method": "mean_splice",
                            "price_concept": "all_inclusive",
                            "level": "national",
                            "entity_id": "IN",
                            "period_id": p_id,
                            "value": None,
                            "tpd_value": None,
                            "naive_value": None,
                            "tpd_index_id": None,
                            "matched_obs": 0,
                            "contributing_cells": 0,
                            "thin_cell_share": 0.0,
                            "spliced_share": 0.0,
                            "surrogate_share": 0.0,
                            "dispersion": 0.0,
                            "ci_lower": None,
                            "ci_upper": None,
                            "contributing_sources": [],
                            "coverage_grade": "D",
                            "grade_reason": (
                                degraded_runs_by_period[p_id]
                                if is_deg
                                else f"No valid collection run in period {p_id}; gap left unbridged."
                            ),
                            "status": "provisional",
                            "updated_at": "",
                            "is_missing_gap": not is_deg,
                            "is_degraded_excluded": is_deg,
                            "degraded_note": degraded_runs_by_period.get(p_id),
                        }
                    )
                else:
                    tpd_info = tpd_rows.get(p_id)
                    latest_index_id = str(row["index_id"])
                    series_points.append(
                        {
                            "index_id": row["index_id"],
                            "series_id": row["series_id"],
                            "series_type": row["series_type"],
                            "estimator": row["estimator"],
                            "splice_method": row["splice_method"],
                            "price_concept": row["price_concept"],
                            "level": row["level"],
                            "entity_id": row["entity_id"],
                            "period_id": p_id,
                            "value": float(row["value"]) if row["value"] is not None else None,
                            "tpd_value": float(tpd_info["value"]) if tpd_info else None,
                            "naive_value": naive_rows.get(p_id),
                            "tpd_index_id": tpd_info["index_id"] if tpd_info else None,
                            "matched_obs": int(row["matched_obs"]),
                            "contributing_cells": int(row["contributing_cells"]),
                            "thin_cell_share": float(row["thin_cell_share"]),
                            "spliced_share": float(row["spliced_share"]),
                            "surrogate_share": float(row["surrogate_share"]),
                            "dispersion": float(row["dispersion"]),
                            "ci_lower": float(row["ci_lower"]) if row["ci_lower"] is not None else None,
                            "ci_upper": float(row["ci_upper"]) if row["ci_upper"] is not None else None,
                            "contributing_sources": json.loads(str(row["contributing_sources_json"] or "[]")),
                            "coverage_grade": row["coverage_grade"],
                            "grade_reason": row["grade_reason"],
                            "status": row["status"],
                            "updated_at": row["updated_at"],
                            "is_missing_gap": False,
                            "is_degraded_excluded": False,
                            "degraded_note": None,
                        }
                    )

            return {
                "data_origin": origin,
                "period_type": period_type,
                "series_type": series_type,
                "horizon_days": effective_horizon,
                "stratum": stratum,
                "base_period": base_period,
                "latest_index_id": latest_index_id,
                "series": series_points,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="GEKS-Jevons (13-period rolling window, Mean Splice) over Horvitz-Thompson route-weighted elementary Jevons cells",
                ),
            }
        finally:
            conn.close()

    @app.get("/index/{index_id}/quality")
    def get_index_quality(index_id: str) -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            row = conn.execute("SELECT * FROM index_value WHERE index_id = ?", (index_id,)).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT * FROM index_value WHERE estimator = 'geks_jevons' AND level = 'national' ORDER BY period_id DESC LIMIT 1"
                ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail=f"Index {index_id} not found")

            matched_obs = int(row["matched_obs"])
            cells = int(row["contributing_cells"])
            thin = float(row["thin_cell_share"])
            surr = float(row["surrogate_share"])
            spliced = float(row["spliced_share"])

            grade_res = evaluate_coverage_grade(
                matched_obs=matched_obs,
                contributing_cells=cells,
                thin_cell_share=thin,
                surrogate_share=surr,
                spliced_share=spliced,
            )

            components = [
                {
                    "key": "matched_obs",
                    "label": "Matched Observations",
                    "measured_value": matched_obs,
                    "formatted_value": str(matched_obs),
                    "unit": "count",
                    "direction": "gte",
                    "thresholds": {"A": 500, "B": 200, "C": 50},
                    "grade": grade_res.component_grades["matched_obs"],
                    "is_binding_worst": "matched_obs" in grade_res.binding_components,
                },
                {
                    "key": "contributing_cells",
                    "label": "Contributing Cells",
                    "measured_value": cells,
                    "formatted_value": str(cells),
                    "unit": "count",
                    "direction": "gte",
                    "thresholds": {"A": 30, "B": 15, "C": 5},
                    "grade": grade_res.component_grades["contributing_cells"],
                    "is_binding_worst": "contributing_cells" in grade_res.binding_components,
                },
                {
                    "key": "thin_cell_share",
                    "label": "Thin-Cell Share (<3 obs/cell)",
                    "measured_value": thin,
                    "formatted_value": f"{thin * 100:.1f}%",
                    "unit": "share",
                    "direction": "lte",
                    "thresholds": {"A": 0.10, "B": 0.25, "C": 0.50},
                    "grade": grade_res.component_grades["thin_cell_share"],
                    "is_binding_worst": "thin_cell_share" in grade_res.binding_components,
                },
                {
                    "key": "surrogate_share",
                    "label": "Surrogate-Product Share",
                    "measured_value": surr,
                    "formatted_value": f"{surr * 100:.1f}%",
                    "unit": "share",
                    "direction": "lte",
                    "thresholds": {"A": 0.05, "B": 0.25, "C": 0.60},
                    "grade": grade_res.component_grades["surrogate_share"],
                    "is_binding_worst": "surrogate_share" in grade_res.binding_components,
                },
                {
                    "key": "spliced_share",
                    "label": "Spliced-Cell Share",
                    "measured_value": spliced,
                    "formatted_value": f"{spliced * 100:.1f}%",
                    "unit": "share",
                    "direction": "lte",
                    "thresholds": {"A": 0.10, "B": 0.30, "C": 0.60},
                    "grade": grade_res.component_grades["spliced_share"],
                    "is_binding_worst": "spliced_share" in grade_res.binding_components,
                },
            ]

            return {
                "index_id": str(row["index_id"]),
                "series_id": str(row["series_id"]),
                "series_type": str(row["series_type"]),
                "period_id": str(row["period_id"]),
                "entity_id": str(row["entity_id"]),
                "level": str(row["level"]),
                "value": float(row["value"]),
                "overall_grade": str(row["coverage_grade"]),
                "grade_reason": str(row["grade_reason"]),
                "status": str(row["status"]),
                "ci_lower": float(row["ci_lower"]) if row["ci_lower"] is not None else None,
                "ci_upper": float(row["ci_upper"]) if row["ci_upper"] is not None else None,
                "dispersion": float(row["dispersion"]),
                "contributing_sources": json.loads(str(row["contributing_sources_json"] or "[]")),
                "components": components,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="Worst-of rule across 5 statutory coverage indicators: overall_grade = min(g_1..g_5); no compensatory averaging.",
                ),
            }
        finally:
            conn.close()

    @app.get("/index/{index_id}/contributions")
    def get_contributions(
        index_id: str,
        dimension: Literal["route", "carrier", "horizon"] = "route",
        period_id: str | None = None,
    ) -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            idx_row = conn.execute("SELECT * FROM index_value WHERE index_id = ?", (index_id,)).fetchone()
            if idx_row is None:
                idx_row = conn.execute(
                    "SELECT * FROM index_value WHERE estimator = 'geks_jevons' AND level = 'national' ORDER BY period_id DESC LIMIT 1"
                ).fetchone()
            if idx_row is None:
                raise HTTPException(status_code=404, detail=f"Index {index_id} not found")

            series_id = str(idx_row["series_id"])
            target_period = period_id or str(idx_row["period_id"])

            rows = conn.execute(
                """
                SELECT * FROM index_contribution
                WHERE series_id = ? AND component_type = ? AND period_id = ?
                ORDER BY ABS(contribution) DESC
                """,
                (series_id, dimension, target_period),
            ).fetchall()

            curr_row = conn.execute(
                "SELECT value FROM index_value WHERE series_id = ? AND period_id = ? AND level = 'national'",
                (series_id, target_period),
            ).fetchone()
            prev_row = conn.execute(
                "SELECT value FROM index_value WHERE series_id = ? AND period_id < ? AND level = 'national' ORDER BY period_id DESC LIMIT 1",
                (series_id, target_period),
            ).fetchone()

            total_curr = float(curr_row["value"]) if curr_row else float(idx_row["value"])
            total_prev = float(prev_row["value"]) if prev_row else total_curr
            total_move = round(total_curr - total_prev, 4)

            items = [
                {
                    "series_id": str(r["series_id"]),
                    "parent_level": str(r["parent_level"]),
                    "parent_entity_id": str(r["parent_entity_id"]),
                    "component_type": str(r["component_type"]),
                    "component_id": str(r["component_id"]),
                    "component_label": str(r["component_id"]),
                    "period_id": str(r["period_id"]),
                    "weight": float(r["weight"]),
                    "component_index_prev": float(r["component_index_prev"]),
                    "component_index_curr": float(r["component_index_curr"]),
                    "contribution": float(r["contribution"]),
                }
                for r in rows
            ]
            sum_contrib = round(sum(i["contribution"] for i in items), 4)
            return {
                "index_id": str(idx_row["index_id"]),
                "series_id": series_id,
                "period_id": target_period,
                "dimension": dimension,
                "total_index_prev": total_prev,
                "total_index_curr": total_curr,
                "total_movement_pts": total_move,
                "sum_of_contributions": sum_contrib,
                "reconciliation_diff": round(total_move - sum_contrib, 4),
                "items": items,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="c_{k,t} = w_k * (I_{k,t} - I_{k,t-1}); sum_k c_{k,t} = I_t - I_{t-1}",
                ),
            }
        finally:
            conn.close()

    @app.get("/index/{index_id}/decomposition")
    def get_decomposition(index_id: str) -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            idx_row = conn.execute("SELECT * FROM index_value WHERE index_id = ?", (index_id,)).fetchone()
            if idx_row is None:
                idx_row = conn.execute(
                    "SELECT * FROM index_value WHERE estimator = 'geks_jevons' AND level = 'national' ORDER BY period_id DESC LIMIT 1"
                ).fetchone()
            if idx_row is None:
                raise HTTPException(status_code=404, detail=f"Index {index_id} not found")

            series_id = str(idx_row["series_id"])
            rows = conn.execute(
                """
                SELECT * FROM index_decomposition
                WHERE series_id = ?
                ORDER BY period_id ASC
                """,
                (series_id,),
            ).fetchall()

            points = [
                {
                    "period_id": str(r["period_id"]),
                    "naive_log_rel": float(r["naive_log_rel"]),
                    "matched_log_rel": float(r["matched_log_rel"]),
                    "composition_effect": float(r["composition_effect"]),
                    "naive_pct_change": round((math.exp(float(r["naive_log_rel"])) - 1.0) * 100.0, 2),
                    "matched_pct_change": round((math.exp(float(r["matched_log_rel"])) - 1.0) * 100.0, 2),
                    "composition_pct_effect": round(
                        ((math.exp(float(r["naive_log_rel"])) - math.exp(float(r["matched_log_rel"]))) * 100.0),
                        2,
                    ),
                }
                for r in rows
            ]

            return {
                "index_id": str(idx_row["index_id"]),
                "series_id": series_id,
                "level": str(idx_row["level"]),
                "entity_id": str(idx_row["entity_id"]),
                "points": points,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="ln(I_naive,t / I_naive,t-1) = matched_log_rel + composition_effect (mix-shift distortion)",
                ),
            }
        finally:
            conn.close()

    @app.get("/index/{index_id}/lineage")
    def get_lineage(index_id: str) -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            idx_row = conn.execute("SELECT * FROM index_value WHERE index_id = ?", (index_id,)).fetchone()
            if idx_row is None:
                idx_row = conn.execute(
                    "SELECT * FROM index_value WHERE estimator = 'geks_jevons' AND level = 'national' ORDER BY period_id DESC LIMIT 1"
                ).fetchone()
            if idx_row is None:
                raise HTTPException(status_code=404, detail=f"Index {index_id} not found")

            period_id = str(idx_row["period_id"])
            series_type = str(idx_row["series_type"])
            price_concept = str(idx_row["price_concept"])

            cp_rows = conn.execute(
                """
                SELECT
                    cp.cell_id, cp.geom_mean, cp.obs_count, cp.dispersion,
                    c.route_id, c.carrier, c.cabin, c.product_identity,
                    c.identity_method, c.horizon_days, c.source,
                    r.origin, r.destination, r.stratum, r.ht_weight
                FROM cell_price cp
                INNER JOIN cell c ON c.cell_id = cp.cell_id
                INNER JOIN route r ON r.route_id = c.route_id
                WHERE cp.period_id = ? AND cp.series_type = ? AND cp.price_concept = ?
                ORDER BY r.ht_weight DESC, c.route_id ASC, c.carrier ASC
                LIMIT 60
                """,
                (period_id, series_type, price_concept),
            ).fetchall()

            cells_out: list[dict[str, Any]] = []
            for cp in cp_rows:
                cell_id = int(cp["cell_id"])
                obs_rows = conn.execute(
                    """
                    SELECT
                        o.*, rq.run_id, rq.source, rq.collected_at, rq.raw_json, rq.parsed_fields_json,
                        cr.started_at AS run_started_at, cr.ended_at AS run_ended_at,
                        cr.queries_sent, cr.quotes_captured, cr.status AS run_status, cr.canary_result
                    FROM observation o
                    INNER JOIN raw_quote rq ON rq.raw_id = o.raw_id
                    INNER JOIN collection_run cr ON cr.run_id = rq.run_id
                    WHERE o.cell_id = ? AND o.period_id = ?
                    ORDER BY o.obs_id ASC
                    """,
                    (cell_id, period_id),
                ).fetchall()

                obs_list = [
                    {
                        "obs_id": int(o["obs_id"]),
                        "raw_id": int(o["raw_id"]),
                        "cell_id": cell_id,
                        "collection_date": str(o["collection_date"]),
                        "period_id": str(o["period_id"]),
                        "departure_date": str(o["departure_date"]),
                        "price_used": float(o["price_used"]) if o["price_used"] is not None else None,
                        "base_fare": float(o["base_fare"]) if o["base_fare"] is not None else None,
                        "taxes": float(o["taxes"]) if o["taxes"] is not None else None,
                        "is_valid": bool(o["is_valid"]),
                        "rejection_reason": o["rejection_reason"],
                        "is_duplicate": bool(o["is_duplicate"]),
                        "is_outlier": bool(o["is_outlier"]),
                        "outlier_z": float(o["outlier_z"] or 0.0),
                        "is_degraded_run": bool(o["is_degraded_run"]),
                        "run_id": str(o["run_id"]),
                        "source": str(o["source"]),
                        "collected_at": str(o["collected_at"]),
                        "raw_json": json.loads(str(o["raw_json"])),
                        "parsed_fields": json.loads(str(o["parsed_fields_json"])),
                        "collection_run": {
                            "run_id": str(o["run_id"]),
                            "source": str(o["source"]),
                            "started_at": str(o["run_started_at"]),
                            "ended_at": o["run_ended_at"],
                            "queries_sent": int(o["queries_sent"]),
                            "quotes_captured": int(o["quotes_captured"]),
                            "status": str(o["run_status"]),
                            "canary_result": str(o["canary_result"]),
                        },
                    }
                    for o in obs_rows
                ]

                cells_out.append(
                    {
                        "cell_id": cell_id,
                        "route_id": str(cp["route_id"]),
                        "origin": str(cp["origin"]),
                        "destination": str(cp["destination"]),
                        "stratum": str(cp["stratum"]),
                        "carrier": str(cp["carrier"]),
                        "cabin": str(cp["cabin"]),
                        "product_identity": str(cp["product_identity"]),
                        "identity_method": str(cp["identity_method"]),
                        "horizon_days": int(cp["horizon_days"]),
                        "source": str(cp["source"]),
                        "geom_mean": float(cp["geom_mean"]),
                        "obs_count": int(cp["obs_count"]),
                        "dispersion": float(cp["dispersion"]),
                        "ht_weight": float(cp["ht_weight"]),
                        "observations": obs_list,
                    }
                )

            return {
                "index": {
                    "index_id": str(idx_row["index_id"]),
                    "series_id": str(idx_row["series_id"]),
                    "series_type": series_type,
                    "estimator": str(idx_row["estimator"]),
                    "splice_method": str(idx_row["splice_method"]),
                    "price_concept": price_concept,
                    "level": str(idx_row["level"]),
                    "entity_id": str(idx_row["entity_id"]),
                    "period_id": period_id,
                    "value": float(idx_row["value"]),
                    "coverage_grade": str(idx_row["coverage_grade"]),
                    "grade_reason": str(idx_row["grade_reason"]),
                    "status": str(idx_row["status"]),
                    "updated_at": str(idx_row["updated_at"]),
                },
                "cells": cells_out,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="4-level immutable audit trail: Index -> Elementary Cell -> Observation -> Immutable Raw Quote JSON & Collection Run",
                ),
            }
        finally:
            conn.close()

    @app.get("/vintages")
    def get_vintages(
        series_id: str = "SER_A_H21_ALL_INCL",
        period_id: str | None = None,
    ) -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            avail_series_rows = conn.execute(
                """
                SELECT DISTINCT series_id, series_type FROM index_value
                WHERE estimator = 'geks_jevons' AND splice_method = 'mean_splice' AND price_concept = 'all_inclusive'
                ORDER BY series_type ASC
                """
            ).fetchall()
            avail_series = [
                {
                    "series_id": str(r["series_id"]),
                    "series_type": str(r["series_type"]),
                    "label": (
                        "Series A — Booking Horizon Fixed (21d Headline)"
                        if r["series_type"] == "A"
                        else "Series B — Departure Date Fixed"
                    ),
                }
                for r in avail_series_rows
            ]

            periods_rows = conn.execute(
                "SELECT DISTINCT period_id FROM index_vintage WHERE series_id = ? ORDER BY period_id DESC",
                (series_id,),
            ).fetchall()
            avail_periods = [str(r["period_id"]) for r in periods_rows]
            target_period = period_id if (period_id and period_id in avail_periods) else (avail_periods[0] if avail_periods else "")

            v_rows = conn.execute(
                """
                SELECT * FROM index_vintage
                WHERE series_id = ? AND period_id = ?
                ORDER BY vintage_id ASC
                """,
                (series_id, target_period),
            ).fetchall()

            vintages = [
                {
                    "vintage_id": int(v["vintage_id"]),
                    "index_id": str(v["index_id"]),
                    "series_id": str(v["series_id"]),
                    "series_type": "B" if "SER_B" in str(v["series_id"]) else "A",
                    "level": str(v["level"]),
                    "entity_id": str(v["entity_id"]),
                    "period_id": str(v["period_id"]),
                    "previous_value": float(v["previous_value"]) if v["previous_value"] is not None else None,
                    "published_value": float(v["published_value"]),
                    "delta": (
                        round(float(v["published_value"]) - float(v["previous_value"]), 4)
                        if v["previous_value"] is not None
                        else None
                    ),
                    "published_at": str(v["published_at"]),
                    "reason": str(v["reason"]),
                    "status": str(v["status"]),
                }
                for v in v_rows
            ]

            return {
                "series_id": series_id,
                "period_id": target_period,
                "available_periods": avail_periods,
                "available_series": avail_series,
                "vintages": vintages,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="Append-only index_vintage ledger tracking provisional -> revised -> final releases",
                ),
            }
        finally:
            conn.close()

    @app.get("/sensitivity")
    def get_sensitivity(series_type: Literal["A", "B"] = "A") -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            rows = conn.execute(
                """
                SELECT period_id, estimator, splice_method, price_concept, value
                FROM index_value
                WHERE series_type = ? AND level = 'national'
                ORDER BY period_id ASC
                """,
                (series_type,),
            ).fetchall()

            by_period: dict[str, dict[str, float]] = {}
            for r in rows:
                p_id = str(r["period_id"])
                slot = by_period.setdefault(p_id, {})
                est = str(r["estimator"])
                splice = str(r["splice_method"])
                concept = str(r["price_concept"])
                val = float(r["value"])
                if est == "geks_jevons" and concept == "all_inclusive" and splice == "mean_splice":
                    slot["all_inclusive"] = val
                    slot["mean_splice"] = val
                    slot["geks_jevons"] = val
                elif est == "geks_jevons" and concept == "base_fare":
                    slot["base_fare"] = val
                elif est == "geks_jevons" and splice == "movement_splice":
                    slot["movement_splice"] = val
                elif est == "geks_jevons" and splice == "window_splice":
                    slot["window_splice"] = val
                elif est == "tpd":
                    slot["tpd"] = val

            period_type = get_period_type(conn)
            raw_periods = sorted(by_period.keys())
            timeline = _enumerate_weekly_gaps(raw_periods) if (period_type == "weekly" and series_type == "A") else raw_periods

            points = [
                {
                    "period_id": p_id,
                    "all_inclusive": by_period.get(p_id, {}).get("all_inclusive"),
                    "base_fare": by_period.get(p_id, {}).get("base_fare"),
                    "mean_splice": by_period.get(p_id, {}).get("mean_splice"),
                    "movement_splice": by_period.get(p_id, {}).get("movement_splice"),
                    "window_splice": by_period.get(p_id, {}).get("window_splice"),
                    "geks_jevons": by_period.get(p_id, {}).get("geks_jevons"),
                    "tpd": by_period.get(p_id, {}).get("tpd"),
                    "is_degraded_excluded": p_id not in by_period,
                }
                for p_id in timeline
            ]

            div_rows = conn.execute(
                "SELECT * FROM estimator_divergence ORDER BY period_id ASC"
            ).fetchall()
            findings = [
                {
                    "level": str(d["level"]),
                    "entity_id": str(d["entity_id"]),
                    "period_id": str(d["period_id"]),
                    "geks_value": float(d["geks_value"]),
                    "tpd_value": float(d["tpd_value"]),
                    "abs_diff": float(d["abs_diff"]),
                    "rel_diff": float(d["rel_diff"]),
                    "tolerance": float(d["tolerance"]),
                    "flagged": bool(d["flagged"]),
                    "interpretation": (
                        f"|GEKS - TPD| = {float(d['abs_diff']):.2f} pts exceeds tolerance ({float(d['tolerance']):.2f}) due to high cell turnover."
                        if d["flagged"]
                        else f"Within tolerance ({float(d['abs_diff']):.2f} <= {float(d['tolerance']):.2f})."
                    ),
                }
                for d in div_rows
            ]

            return {
                "series_type": series_type,
                "level": "national",
                "entity_id": "IN",
                "points": points,
                "divergence_findings": findings,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="Sensitivity suite: All-Inclusive vs Base Fare; Mean vs Movement vs Window Splice; GEKS-Jevons vs TPD",
                ),
            }
        finally:
            conn.close()

    @app.get("/collection/log")
    def get_collection_log() -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            runs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM collection_run ORDER BY started_at DESC"
                ).fetchall()
            ]
            req_logs = [
                {
                    "log_id": int(r["log_id"]),
                    "run_id": str(r["run_id"]),
                    "host": str(r["host"]),
                    "url_path": str(r["url_path"]),
                    "robots_allowed": bool(r["robots_allowed"]),
                    "request_succeeded": bool(r["request_succeeded"]),
                    "http_status": int(r["http_status"]) if r["http_status"] is not None else None,
                    "delay_sec": float(r["delay_sec"]),
                    "robots_directives": r["robots_directives"],
                    "host_req_rate": float(r["host_req_rate"]) if r["host_req_rate"] is not None else None,
                    "logged_at": str(r["logged_at"]),
                }
                for r in conn.execute(
                    "SELECT * FROM request_log ORDER BY logged_at DESC LIMIT 200"
                ).fetchall()
            ]
            return {
                "runs": runs,
                "request_logs": req_logs,
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="Politeness & Canary Governance: separate robots_allowed vs request_succeeded and strict canary quote bounds",
                ),
            }
        finally:
            conn.close()

    @app.get("/sources/status")
    def get_sources_status() -> dict[str, Any]:
        conn = _open_real_ro()
        try:
            rows = conn.execute(
                "SELECT * FROM source_status ORDER BY status_date ASC, source ASC"
            ).fetchall()
            entries = [dict(r) for r in rows]
            dates = sorted({str(r["status_date"]) for r in rows})
            sources = sorted({str(r["source"]) for r in rows})
            latest_date = dates[-1] if dates else None
            latest_entries = [e for e in entries if e["status_date"] == latest_date]
            return {
                "dates": dates,
                "sources": sources,
                "entries": entries,
                "summary": {
                    "working_count": sum(1 for e in latest_entries if e["status"] == "working"),
                    "degraded_count": sum(1 for e in latest_entries if e["status"] == "degraded"),
                    "blocked_count": sum(1 for e in latest_entries if e["status"] == "blocked"),
                },
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="Daily source availability matrix recorded per source_date",
                ),
            }
        finally:
            conn.close()

    @app.get("/synthetic/check")
    def get_synthetic_check() -> dict[str, Any]:
        conn = _open_synthetic_ro()
        try:
            validate_data_origin(conn, "synthetic")
            check_rows = conn.execute(
                "SELECT * FROM synthetic_check ORDER BY id ASC"
            ).fetchall()
            idx_rows = conn.execute(
                """
                SELECT entity_id AS scenario, estimator, period_id, value
                FROM index_value
                WHERE level = 'synthetic_scenario'
                ORDER BY entity_id ASC, period_id ASC
                """
            ).fetchall()

            scenario_titles = {
                "steady_trend": ("Steady +0.4%/Day Inflation Trend", "Controlled multiplicative trend across active routes."),
                "festival_spike": ("Festival Demand Spike & Revert", "Sharp holiday surge followed by post-festival reversion."),
                "heavy_mix_shift": ("Heavy Bucket Mix-Shift (Zero True Inflation)", "Flat underlying fares while cheap L14SAVER buckets sell out."),
                "missing_days": ("Missing Days & Unbridged Gap Recovery", "Consecutive missing collection days test non-drift chaining."),
                "route_entry_exit": ("Dynamic Frame Entry & Exit", "High-fare regional routes enter and exit mid-series."),
                "outlier_burst": ("Injected Scraper Outlier Burst", "5% erroneous 4.8x fares test robust MAD outlier filtering."),
            }
            est_labels = {
                "geks_jevons": "GEKS-Jevons (13p Mean Splice)",
                "tpd": "Time Product Dummy (WLS)",
                "naive_mean": "Naive Mean (Not fit for use)",
            }

            series_by_scenario: dict[str, dict[str, dict[str, float]]] = {}
            for r in idx_rows:
                sc = str(r["scenario"])
                p_id = str(r["period_id"])
                series_by_scenario.setdefault(sc, {}).setdefault(p_id, {})[str(r["estimator"])] = float(r["value"])

            metrics_by_scenario: dict[str, list[dict[str, Any]]] = {}
            ts_by_scenario: dict[str, str] = {}
            for c in check_rows:
                sc = str(c["scenario"])
                ts_by_scenario[sc] = str(c["run_timestamp"])
                metrics_by_scenario.setdefault(sc, []).append(
                    {
                        "estimator": str(c["estimator"]),
                        "label": est_labels.get(str(c["estimator"]), str(c["estimator"])),
                        "mae": float(c["mae"]),
                        "rmse": float(c["rmse"]),
                        "max_abs_error": float(c["max_abs_error"]),
                        "drift_error": float(c["drift_error"]),
                        "recovered_truth": bool(c["recovered_truth"]),
                    }
                )

            scenarios_out = []
            for sc in ("steady_trend", "festival_spike", "heavy_mix_shift", "missing_days", "route_entry_exit", "outlier_burst"):
                if sc not in metrics_by_scenario:
                    continue
                title, desc = scenario_titles[sc]
                p_map = series_by_scenario.get(sc, {})
                series_list = [
                    {
                        "period_id": p_id,
                        "true_index": p_map[p_id].get("true_index"),
                        "geks_jevons": p_map[p_id].get("geks_jevons"),
                        "tpd": p_map[p_id].get("tpd"),
                        "naive_mean": p_map[p_id].get("naive_mean"),
                    }
                    for p_id in sorted(p_map.keys())
                ]
                scenarios_out.append(
                    {
                        "scenario": sc,
                        "title": title,
                        "description": desc,
                        "run_timestamp": ts_by_scenario.get(sc, ""),
                        "series": series_list,
                        "metrics": metrics_by_scenario[sc],
                    }
                )

            synth_target = _synthetic_db_target()
            safe_db_label = (
                "supabase:airis_synthetic"
                if is_postgres_dsn(synth_target)
                else str(synth_target)
            )
            return {
                "data_origin": "synthetic",
                "db_path": safe_db_label,
                "scenarios": scenarios_out,
                "methodology": _build_methodology(
                    conn,
                    data_origin="synthetic",
                    formula="Controlled Truth Lab evaluates MAE, RMSE, Max Abs Error, and Drift Error against known generative index in synthetic.db",
                    caveats=["SYNTHETIC TRUTH LAB — NOT REAL FARES. Physically isolated in data/synthetic.db."],
                ),
            }
        finally:
            conn.close()

    @app.get("/export/json")
    def export_json() -> Response:
        conn = _open_real_ro()
        try:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM index_value ORDER BY series_type ASC, estimator ASC, period_id ASC"
                ).fetchall()
            ]
            payload = {
                "data_origin": "real",
                "methodology": _build_methodology(
                    conn,
                    data_origin="real",
                    formula="GEKS-Jevons (13-period rolling window, Mean Splice) & TPD WLS",
                ),
                "records": rows,
            }
            return JSONResponse(
                content=payload,
                headers={"Content-Disposition": 'attachment; filename="airfare_index_export.json"'},
            )
        finally:
            conn.close()

    @app.get("/export/csv")
    def export_csv() -> Response:
        conn = _open_real_ro()
        try:
            rows = conn.execute(
                """
                SELECT index_id, series_id, series_type, estimator, splice_method,
                       price_concept, level, entity_id, period_id, value,
                       matched_obs, contributing_cells, thin_cell_share,
                       spliced_share, surrogate_share, coverage_grade, status, updated_at
                FROM index_value
                ORDER BY series_type ASC, estimator ASC, period_id ASC
                """
            ).fetchall()
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "index_id", "series_id", "series_type", "estimator", "splice_method",
                    "price_concept", "level", "entity_id", "period_id", "value",
                    "matched_obs", "contributing_cells", "thin_cell_share",
                    "spliced_share", "surrogate_share", "coverage_grade", "status", "updated_at",
                ]
            )
            for r in rows:
                writer.writerow([r[col] for col in r.keys()])
            return PlainTextResponse(
                content=buf.getvalue(),
                media_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="airfare_index_export.csv"'},
            )
        finally:
            conn.close()

    @app.get("/export/sdmx")
    def export_sdmx(sdmx_format: Literal["csv", "json"] = Query(default="csv")) -> Response:
        conn = _open_real_ro()
        try:
            rows = conn.execute(
                """
                SELECT series_id, series_type, estimator, price_concept,
                       entity_id, period_id, value, coverage_grade, status
                FROM index_value
                WHERE estimator IN ('geks_jevons', 'tpd') AND price_concept = 'all_inclusive'
                ORDER BY series_type ASC, estimator ASC, period_id ASC
                """
            ).fetchall()

            if sdmx_format == "json":
                sdmx_payload = {
                    "meta": {
                        "schema": "SDMX-JSON 2.0",
                        "agencyID": "IN_MOSPI",
                        "id": "DF_AIRFARE_INDEX",
                        "data_origin": "real",
                    },
                    "data": {
                        "dataSets": [
                            {
                                "action": "Information",
                                "observations": [
                                    {
                                        "SERIES_ID": r["series_id"],
                                        "SERIES_TYPE": r["series_type"],
                                        "ESTIMATOR": r["estimator"],
                                        "REF_AREA": r["entity_id"],
                                        "TIME_PERIOD": r["period_id"],
                                        "OBS_VALUE": float(r["value"]),
                                        "COVERAGE_GRADE": r["coverage_grade"],
                                        "OBS_STATUS": r["status"],
                                    }
                                    for r in rows
                                ],
                            }
                        ]
                    },
                }
                return JSONResponse(
                    content=sdmx_payload,
                    headers={"Content-Disposition": 'attachment; filename="airfare_index_sdmx.json"'},
                )

            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "DATAFLOW", "SERIES_ID", "SERIES_TYPE", "ESTIMATOR",
                    "PRICE_CONCEPT", "REF_AREA", "TIME_PERIOD",
                    "OBS_VALUE", "COVERAGE_GRADE", "OBS_STATUS",
                ]
            )
            for r in rows:
                writer.writerow(
                    [
                        "IN_MOSPI:DF_AIRFARE_INDEX(1.0)",
                        r["series_id"],
                        r["series_type"],
                        r["estimator"],
                        r["price_concept"],
                        r["entity_id"],
                        r["period_id"],
                        r["value"],
                        r["coverage_grade"],
                        r["status"],
                    ]
                )
            return PlainTextResponse(
                content=buf.getvalue(),
                media_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="airfare_index_sdmx_v2.csv"'},
            )
        finally:
            conn.close()

    # Mount static frontend dist/ with SPA catch-all routing (excluding API routes)
    dist_path = _dist_dir()
    assets_dir = dist_path / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="static-assets")

    api_prefixes = (
        "index",
        "vintages",
        "sensitivity",
        "collection",
        "sources",
        "synthetic",
        "export",
        "health",
        "docs",
        "openapi.json",
    )

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> Response:
        first_seg = full_path.split("/", 1)[0]
        if first_seg in api_prefixes:
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = (dist_path / full_path).resolve()
        if full_path and candidate.is_file() and dist_path.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        index_html = dist_path / "index.html"
        if index_html.is_file():
            return FileResponse(str(index_html))
        return JSONResponse(
            status_code=200,
            content={
                "message": "Airfare Index API is running. Build frontend (`npm run build` in frontend/) to serve the dashboard at /."
            },
        )

    return app


app = create_app()
