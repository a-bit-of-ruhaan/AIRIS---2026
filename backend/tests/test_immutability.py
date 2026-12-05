"""Verification test: raw_quote is strictly append-only and immutable at the SQLite level."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from db.connection import get_rw_connection, init_database


def _insert_sample_raw_quote(conn: sqlite3.Connection) -> int:
    with conn:
        conn.execute(
            """
            INSERT INTO collection_run (
                run_id, source, started_at, ended_at, queries_sent,
                quotes_captured, expected_min, expected_max, status, canary_result
            ) VALUES (
                'run-imm-1', 'airline_direct', '2026-12-04T00:00:00Z', '2026-12-04T00:01:00Z',
                1, 1, 1, 10, 'ok', 'pass'
            )
            """
        )
        cur = conn.execute(
            """
            INSERT INTO raw_quote (
                run_id, source, collected_at, collection_date,
                origin, destination, departure_date, horizon_days,
                raw_json, parsed_fields_json
            ) VALUES (
                'run-imm-1', 'airline_direct', '2026-12-04T00:00:30Z', '2026-12-04',
                'DEL', 'BOM', '2026-12-25', 21,
                '{"fare": 5400}', '{"total_fare": 5400}'
            )
            """
        )
        return int(cur.lastrowid)


def test_raw_quote_blocks_update_and_delete(tmp_path: Path) -> None:
    """SQLite BEFORE UPDATE and BEFORE DELETE triggers must abort mutations on raw_quote."""
    db_path = tmp_path / "test_real.db"
    init_database(db_path, data_origin="real")
    conn = get_rw_connection(db_path, expected_origin="real")
    try:
        raw_id = _insert_sample_raw_quote(conn)

        with pytest.raises((sqlite3.DatabaseError, sqlite3.IntegrityError), match="raw_quote is immutable"):
            conn.execute("UPDATE raw_quote SET origin = 'MAA' WHERE raw_id = ?", (raw_id,))

        with pytest.raises((sqlite3.DatabaseError, sqlite3.IntegrityError), match="raw_quote is immutable"):
            conn.execute("DELETE FROM raw_quote WHERE raw_id = ?", (raw_id,))

        row = conn.execute("SELECT origin, destination, raw_json FROM raw_quote WHERE raw_id = ?", (raw_id,)).fetchone()
        assert row is not None
        assert row["origin"] == "DEL"
        assert row["destination"] == "BOM"
        assert row["raw_json"] == '{"fare": 5400}'
    finally:
        conn.close()
