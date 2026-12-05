"""End-to-end tests for collection, normalisation, index estimators, synthetic Truth Lab, and FastAPI endpoints."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cli import main as cli_main
from db.connection import get_ro_connection
from index.estimators import evaluate_coverage_grade
from serve.app import create_app


def test_worst_of_coverage_grade_rule() -> None:
    res_a = evaluate_coverage_grade(
        matched_obs=550,
        contributing_cells=35,
        thin_cell_share=0.08,
        surrogate_share=0.04,
        spliced_share=0.09,
    )
    assert res_a.overall_grade == "A"

    # High obs/cells cannot compensate for high thin_cell_share (no averaging)
    res_c = evaluate_coverage_grade(
        matched_obs=900,
        contributing_cells=45,
        thin_cell_share=0.40,
        surrogate_share=0.01,
        spliced_share=0.02,
    )
    assert res_c.overall_grade == "C"
    assert "thin_cell_share" in res_c.binding_components


def test_full_real_and_synthetic_pipeline_and_fastapi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_db = tmp_path / "real.db"
    synth_db = tmp_path / "synthetic.db"

    assert cli_main(["seed-real", "--db", str(real_db)]) == 0
    assert cli_main(["run-synthetic", "--db", str(synth_db)]) == 0

    # Verify DB contents directly
    ro_real = get_ro_connection(real_db, expected_origin="real")
    try:
        outliers = ro_real.execute("SELECT COUNT(*) FROM observation WHERE is_outlier = 1").fetchone()[0]
        dups = ro_real.execute("SELECT COUNT(*) FROM observation WHERE is_duplicate = 1").fetchone()[0]
        degraded = ro_real.execute("SELECT COUNT(*) FROM observation WHERE is_degraded_run = 1").fetchone()[0]
        assert outliers >= 1
        assert dups >= 1
        assert degraded >= 1
    finally:
        ro_real.close()

    monkeypatch.setenv("AIRIS_REAL_DB", str(real_db))
    monkeypatch.setenv("AIRIS_SYNTHETIC_DB", str(synth_db))
    app = create_app()
    client = TestClient(app)

    assert client.get("/health").status_code == 200

    idx_resp = client.get("/index?series_type=A&stratum=all")
    assert idx_resp.status_code == 200
    idx_data = idx_resp.json()
    assert idx_data["data_origin"] == "real"
    assert idx_data["latest_index_id"] is not None
    # Verify degraded week W41 and missing week W42 appear as null gaps
    null_gaps = [p for p in idx_data["series"] if p["value"] is None]
    assert len(null_gaps) >= 2
    assert any(p["is_degraded_excluded"] for p in null_gaps)
    assert any(p["is_missing_gap"] for p in null_gaps)

    latest_id = idx_data["latest_index_id"]

    q_resp = client.get(f"/index/{latest_id}/quality")
    assert q_resp.status_code == 200
    assert len(q_resp.json()["components"]) == 5

    c_resp = client.get(f"/index/{latest_id}/contributions?dimension=route")
    assert c_resp.status_code == 200
    assert abs(c_resp.json()["reconciliation_diff"]) < 0.01

    d_resp = client.get(f"/index/{latest_id}/decomposition")
    assert d_resp.status_code == 200
    assert len(d_resp.json()["points"]) > 0

    l_resp = client.get(f"/index/{latest_id}/lineage")
    assert l_resp.status_code == 200
    assert len(l_resp.json()["cells"]) > 0

    v_resp = client.get("/vintages?series_id=SER_A_H21_ALL_INCL")
    assert v_resp.status_code == 200
    assert len(v_resp.json()["vintages"]) >= 1

    s_resp = client.get("/sensitivity?series_type=A")
    assert s_resp.status_code == 200
    assert len(s_resp.json()["points"]) > 0

    col_resp = client.get("/collection/log")
    assert col_resp.status_code == 200
    req_logs = col_resp.json()["request_logs"]
    assert any(r["robots_allowed"] is True and r["request_succeeded"] is False for r in req_logs)

    src_resp = client.get("/sources/status")
    assert src_resp.status_code == 200
    assert src_resp.json()["summary"]["blocked_count"] >= 1

    syn_resp = client.get("/synthetic/check")
    assert syn_resp.status_code == 200
    syn_data = syn_resp.json()
    assert syn_data["data_origin"] == "synthetic"
    assert len(syn_data["scenarios"]) == 6
    mix_shift = next(s for s in syn_data["scenarios"] if s["scenario"] == "heavy_mix_shift")
    geks_metric = next(m for m in mix_shift["metrics"] if m["estimator"] == "geks_jevons")
    naive_metric = next(m for m in mix_shift["metrics"] if m["estimator"] == "naive_mean")
    assert geks_metric["recovered_truth"] is True
    assert naive_metric["recovered_truth"] is False

    assert client.get("/export/json").status_code == 200
    assert client.get("/export/csv").status_code == 200
    assert client.get("/export/sdmx").status_code == 200
    assert client.get("/export/sdmx?sdmx_format=json").status_code == 200
