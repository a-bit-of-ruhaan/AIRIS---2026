"""SQLite connection management, PRAGMA tuning, and data_origin isolation guards."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Literal

DataOrigin = Literal["real", "synthetic"]
PeriodType = Literal["weekly", "daily"]

SCHEMA_VERSION = "1.0.0"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DEFAULT_REAL_DB = PROJECT_ROOT / "data" / "real.db"
DEFAULT_SYNTHETIC_DB = PROJECT_ROOT / "data" / "synthetic.db"

VALID_ORIGINS: frozenset[str] = frozenset({"real", "synthetic"})
VALID_PERIOD_TYPES: frozenset[str] = frozenset({"weekly", "daily"})


class DataOriginError(RuntimeError):
    """Raised when real and synthetic data or database origins are mixed or invalid."""


def _check_path_origin_consistency(db_path: Path, expected_origin: DataOrigin) -> None:
    """Reject obvious filename mismatches such as opening real.db as synthetic."""
    name = db_path.name.lower()
    if name == "real.db" and expected_origin != "real":
        raise DataOriginError(
            f"Refusing to access '{db_path}' with origin '{expected_origin}': "
            "real.db is strictly reserved for data_origin='real'."
        )
    if name == "synthetic.db" and expected_origin != "synthetic":
        raise DataOriginError(
            f"Refusing to access '{db_path}' with origin '{expected_origin}': "
            "synthetic.db is strictly reserved for data_origin='synthetic'."
        )


def _apply_rw_pragmas(conn: sqlite3.Connection) -> None:
    """Apply performance and integrity PRAGMAs required for RW connections."""
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -64000;")


def _apply_ro_pragmas(conn: sqlite3.Connection) -> None:
    """Apply read-only safety and cache PRAGMAs."""
    conn.execute("PRAGMA query_only = ON;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -64000;")


def get_meta_value(conn: sqlite3.Connection, key: str) -> str | None:
    """Fetch a value from the meta table, returning None if table/key is absent."""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    except sqlite3.OperationalError as exc:
        raise DataOriginError(f"Database is not properly initialised (meta table missing): {exc}") from exc
    if row is None:
        return None
    return str(row[0])


def validate_data_origin(
    conn: sqlite3.Connection,
    expected_origin: DataOrigin | None = None,
) -> DataOrigin:
    """Validate and return the database's meta.data_origin stamp.

    Raises DataOriginError if missing, invalid, or mismatched with expected_origin.
    """
    actual = get_meta_value(conn, "data_origin")
    if actual not in VALID_ORIGINS:
        raise DataOriginError(
            f"Invalid or missing meta.data_origin={actual!r}. "
            "Database must be initialised with 'real' or 'synthetic'."
        )
    if expected_origin is not None:
        if expected_origin not in VALID_ORIGINS:
            raise DataOriginError(f"Invalid expected_origin={expected_origin!r}.")
        if actual != expected_origin:
            raise DataOriginError(
                f"Database origin mismatch: database has data_origin={actual!r}, "
                f"but operation requires {expected_origin!r}."
            )
    return actual  # type: ignore[return-value]


def assert_origin_compatible(conn: sqlite3.Connection, payload_origin: str) -> DataOrigin:
    """Ensure an incoming payload/dataset origin matches the target database's meta.data_origin."""
    if payload_origin not in VALID_ORIGINS:
        raise DataOriginError(f"Invalid payload_origin={payload_origin!r}; expected 'real' or 'synthetic'.")
    db_origin = validate_data_origin(conn)
    if db_origin != payload_origin:
        raise DataOriginError(
            f"Cross-origin write blocked: payload origin is {payload_origin!r}, "
            f"target database has data_origin={db_origin!r}."
        )
    return db_origin


def get_period_type(conn: sqlite3.Connection) -> PeriodType:
    """Read and validate meta.period_type ('weekly' or 'daily')."""
    period_type = get_meta_value(conn, "period_type")
    if period_type not in VALID_PERIOD_TYPES:
        raise DataOriginError(f"Invalid or missing meta.period_type={period_type!r}.")
    return period_type  # type: ignore[return-value]


def get_rw_connection(
    db_path: Path | str,
    expected_origin: DataOrigin | None = None,
) -> sqlite3.Connection:
    """Open a tuned read-write SQLite connection and optionally validate data_origin."""
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    if expected_origin is not None:
        _check_path_origin_consistency(path, expected_origin)

    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        _apply_rw_pragmas(conn)
        if expected_origin is not None:
            validate_data_origin(conn, expected_origin)
    except Exception:
        conn.close()
        raise
    return conn


def get_ro_connection(
    db_path: Path | str,
    expected_origin: DataOrigin | None = None,
) -> sqlite3.Connection:
    """Open a strict read-only SQLite URI connection (`mode=ro`) and validate data_origin."""
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    if expected_origin is not None:
        _check_path_origin_consistency(path, expected_origin)

    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        _apply_ro_pragmas(conn)
        if expected_origin is not None:
            validate_data_origin(conn, expected_origin)
    except Exception:
        conn.close()
        raise
    return conn


def init_database(
    db_path: Path | str,
    data_origin: DataOrigin,
    period_type: PeriodType | None = None,
    overwrite: bool = False,
) -> Path:
    """Initialise a SQLite database with the full schema and immutable origin stamp."""
    if data_origin not in VALID_ORIGINS:
        raise DataOriginError(f"Invalid data_origin={data_origin!r}; must be 'real' or 'synthetic'.")

    resolved_period_type: PeriodType = period_type or ("weekly" if data_origin == "real" else "daily")
    if resolved_period_type not in VALID_PERIOD_TYPES:
        raise ValueError(f"Invalid period_type={resolved_period_type!r}; must be 'weekly' or 'daily'.")

    path = Path(db_path)
    _check_path_origin_consistency(path, data_origin)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        # Verify existing origin before doing anything (never silently mix origins).
        check_conn = sqlite3.connect(str(path), timeout=30.0)
        try:
            tables = {
                r[0]
                for r in check_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "meta" in tables:
                existing_origin = get_meta_value(check_conn, "data_origin")
                if existing_origin is not None and existing_origin != data_origin:
                    raise DataOriginError(
                        f"Cannot initialise '{path}' with data_origin={data_origin!r}: "
                        f"existing database has data_origin={existing_origin!r}."
                    )
        finally:
            check_conn.close()

        if overwrite:
            for suffix in ("", "-wal", "-shm", "-journal"):
                sidecar = Path(f"{path}{suffix}")
                if sidecar.exists():
                    sidecar.unlink()

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        _apply_rw_pragmas(conn)
        conn.executescript(schema_sql)
        with conn:
            conn.execute(
                "INSERT OR IGNORE INTO meta (key, value) VALUES ('data_origin', ?)",
                (data_origin,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
                (SCHEMA_VERSION,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('period_type', ?)",
                (resolved_period_type,),
            )
        validate_data_origin(conn, data_origin)
    finally:
        conn.close()

    return path
