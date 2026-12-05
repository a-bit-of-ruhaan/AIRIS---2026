"""Phase 1 tests for sampling frame, PPS certainty handling, horizons, and CLI init-db."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from cli import main as cli_main
from db.connection import get_period_type, get_ro_connection, validate_data_origin
from frame.horizons import (
    FIXED_HORIZONS,
    compute_departure_date,
    period_id_for_series,
)
from frame.query_gen import generate_query_specs
from frame.sampling import (
    VALID_STRATA,
    SeedRoute,
    load_routes_seed,
    sample_stratified_pps,
)


def test_seed_file_has_50_routes_across_3_strata() -> None:
    routes = load_routes_seed()
    assert len(routes) == 50
    strata_present = {r.stratum for r in routes}
    assert strata_present == set(VALID_STRATA)
    assert all(r.weight_provenance == "illustrative" for r in routes)


def test_pps_sampling_certainty_and_ht_weights_sum_to_one() -> None:
    synthetic_candidates = [
        SeedRoute("R-BIG", "DEL", "BOM", "metro_trunk", 10000.0, "illustrative"),
        SeedRoute("R-MED1", "DEL", "BLR", "metro_trunk", 1000.0, "illustrative"),
        SeedRoute("R-MED2", "BOM", "BLR", "metro_trunk", 1000.0, "illustrative"),
        SeedRoute("R-MED3", "DEL", "MAA", "metro_trunk", 1000.0, "illustrative"),
        SeedRoute("R-THIN1", "GAU", "IMF", "thin_regional", 400.0, "illustrative"),
        SeedRoute("R-THIN2", "GAU", "DIB", "thin_regional", 200.0, "illustrative"),
    ]
    sampled = sample_stratified_pps(
        synthetic_candidates,
        stratum_sample_sizes={"metro_trunk": 2, "metro_tier2": 0, "thin_regional": 1},
        seed=12345,
    )
    by_id = {r.route_id: r for r in sampled}
    # R-BIG has initial pi = 2 * 10000 / 13000 > 1 -> must be selected with certainty (pi = 1.0)
    assert "R-BIG" in by_id
    assert by_id["R-BIG"].inclusion_prob == pytest.approx(1.0)
    assert len(sampled) == 3
    assert sum(r.ht_weight for r in sampled) == pytest.approx(1.0, abs=1e-12)

    # Same seed yields identical sample
    sampled_repeat = sample_stratified_pps(
        synthetic_candidates,
        stratum_sample_sizes={"metro_trunk": 2, "metro_tier2": 0, "thin_regional": 1},
        seed=12345,
    )
    assert sampled == sampled_repeat


def test_horizons_and_series_mapping() -> None:
    assert FIXED_HORIZONS == (1, 7, 14, 21, 30, 45, 60)
    col_date = date(2026, 12, 4)
    dep_date = compute_departure_date(col_date, 21)
    assert dep_date == date(2026, 12, 25)

    # Series A tracks collection period; Series B tracks departure period
    assert period_id_for_series(col_date, dep_date, "A", "weekly") == "2026-W49"
    assert period_id_for_series(col_date, dep_date, "B", "weekly") == "2026-W52"
    assert period_id_for_series(col_date, dep_date, "A", "daily") == "2026-12-04"
    assert period_id_for_series(col_date, dep_date, "B", "daily") == "2026-12-25"


def test_cli_init_db_and_query_generation(tmp_path: Path) -> None:
    real_db = tmp_path / "real.db"
    rc = cli_main(["init-db", "--origin", "real", "--db", str(real_db)])
    assert rc == 0
    assert real_db.exists()

    conn = get_ro_connection(real_db, expected_origin="real")
    try:
        assert validate_data_origin(conn) == "real"
        assert get_period_type(conn) == "weekly"

        routes = conn.execute("SELECT * FROM route").fetchall()
        assert len(routes) == 50
        assert sum(float(r["ht_weight"]) for r in routes) == pytest.approx(1.0, abs=1e-12)

        specs = generate_query_specs(
            conn,
            collection_date=date(2026, 12, 4),
            sources=["airline_direct", "ota_json"],
        )
        assert len(specs) == 50 * len(FIXED_HORIZONS) * 2
    finally:
        conn.close()
