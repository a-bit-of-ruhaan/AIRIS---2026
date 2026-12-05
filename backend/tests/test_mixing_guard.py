"""Verification test: physical isolation and data_origin mixing guards."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from db.connection import (
    DataOriginError,
    assert_origin_compatible,
    get_ro_connection,
    get_rw_connection,
    init_database,
)


def test_cross_origin_open_rejected(tmp_path: Path) -> None:
    """Opening real DB as synthetic (or vice versa) must raise DataOriginError."""
    real_db = init_database(tmp_path / "custom_real.db", data_origin="real")
    synth_db = init_database(tmp_path / "custom_synth.db", data_origin="synthetic")

    with pytest.raises(DataOriginError, match="origin mismatch"):
        get_rw_connection(real_db, expected_origin="synthetic")

    with pytest.raises(DataOriginError, match="origin mismatch"):
        get_ro_connection(real_db, expected_origin="synthetic")

    with pytest.raises(DataOriginError, match="origin mismatch"):
        get_rw_connection(synth_db, expected_origin="real")

    with pytest.raises(DataOriginError, match="origin mismatch"):
        get_ro_connection(synth_db, expected_origin="real")


def test_filename_origin_guard(tmp_path: Path) -> None:
    """real.db and synthetic.db filenames are strictly locked to their respective origins."""
    with pytest.raises(DataOriginError, match="real.db"):
        init_database(tmp_path / "real.db", data_origin="synthetic")

    with pytest.raises(DataOriginError, match="synthetic.db"):
        init_database(tmp_path / "synthetic.db", data_origin="real")


def test_assert_origin_compatible_blocks_cross_origin_payload(tmp_path: Path) -> None:
    """Payload origin must match target DB meta.data_origin before any write occurs."""
    real_db = init_database(tmp_path / "real.db", data_origin="real")
    conn = get_rw_connection(real_db, expected_origin="real")
    try:
        assert assert_origin_compatible(conn, "real") == "real"
        with pytest.raises(DataOriginError, match="Cross-origin write blocked"):
            assert_origin_compatible(conn, "synthetic")
    finally:
        conn.close()


def test_reinit_with_wrong_origin_rejected(tmp_path: Path) -> None:
    """Re-initialising an existing database with a different origin must fail."""
    db_path = init_database(tmp_path / "isolated.db", data_origin="real")
    with pytest.raises(DataOriginError, match="Cannot initialise"):
        init_database(db_path, data_origin="synthetic", overwrite=True)


def test_ro_connection_rejects_writes(tmp_path: Path) -> None:
    """Read-only URI connection must reject any write statement."""
    db_path = init_database(tmp_path / "real.db", data_origin="real")
    ro_conn = get_ro_connection(db_path, expected_origin="real")
    try:
        with pytest.raises(sqlite3.OperationalError):
            ro_conn.execute("INSERT INTO meta (key, value) VALUES ('tamper', '1')")
    finally:
        ro_conn.close()
