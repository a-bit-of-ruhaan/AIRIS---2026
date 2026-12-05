"""Tests for Supabase PostgreSQL compatibility layer and schema parity."""

from __future__ import annotations

from db.connection import (
    POSTGRES_SCHEMA_PATH,
    POSTGRES_SCHEMAS,
    CompatRow,
    _ensure_supabase_ssl,
    _qmark_to_pyformat,
    is_postgres_dsn,
)


def test_qmark_placeholder_conversion_ignores_string_literals() -> None:
    sql = "SELECT * FROM meta WHERE key = ? AND note != 'is_valid?'"
    assert _qmark_to_pyformat(sql) == "SELECT * FROM meta WHERE key = %s AND note != 'is_valid?'"


def test_supabase_ssl_and_dsn_detection() -> None:
    dsn = "postgresql://postgres.abc:secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    assert is_postgres_dsn(dsn) is True
    assert is_postgres_dsn("data/real.db") is False
    secured = _ensure_supabase_ssl(dsn)
    assert "sslmode=require" in secured
    assert POSTGRES_SCHEMAS == {"real": "airis_real", "synthetic": "airis_synthetic"}


def test_compat_row_supports_key_and_positional_indexing() -> None:
    row = CompatRow({"index_id": "idx_1", "value": 108.42})
    assert row["index_id"] == "idx_1"
    assert row["value"] == 108.42
    assert row[0] == "idx_1"
    assert row[1] == 108.42


def test_postgres_schema_contains_all_tables_and_immutability_trigger() -> None:
    ddl = POSTGRES_SCHEMA_PATH.read_text(encoding="utf-8")
    for tbl in (
        "meta",
        "route",
        "frame_membership",
        "collection_run",
        "source_status",
        "request_log",
        "raw_quote",
        "cell",
        "observation",
        "cell_price",
        "index_value",
        "index_vintage",
        "index_contribution",
        "index_decomposition",
        "estimator_divergence",
        "synthetic_check",
        "output_digest",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in ddl
    assert "prevent_raw_quote_mutation" in ddl
    assert "trg_raw_quote_no_update" in ddl
    assert "trg_raw_quote_no_delete" in ddl
