"""Database connection management (SQLite + Supabase PostgreSQL), tuning, and data_origin isolation guards."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Literal, Sequence
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

DataOrigin = Literal["real", "synthetic"]
PeriodType = Literal["weekly", "daily"]

SCHEMA_VERSION = "1.0.0"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
POSTGRES_SCHEMA_PATH = Path(__file__).resolve().parent / "schema_postgres.sql"
DEFAULT_REAL_DB = PROJECT_ROOT / "data" / "real.db"
DEFAULT_SYNTHETIC_DB = PROJECT_ROOT / "data" / "synthetic.db"

POSTGRES_SCHEMAS: dict[DataOrigin, str] = {
    "real": "airis_real",
    "synthetic": "airis_synthetic",
}

VALID_ORIGINS: frozenset[str] = frozenset({"real", "synthetic"})
VALID_PERIOD_TYPES: frozenset[str] = frozenset({"weekly", "daily"})


class DataOriginError(RuntimeError):
    """Raised when real and synthetic data or database origins are mixed or invalid."""


def get_postgres_url() -> str | None:
    """Return configured Supabase/PostgreSQL connection URI if present in environment."""
    url = os.environ.get("SUPABASE_DB_URL") or os.environ.get("DATABASE_URL")
    if url and url.strip():
        return url.strip()
    return None


def is_postgres_dsn(target: Path | str | None) -> bool:
    """Return True if target represents a PostgreSQL/Supabase connection URI."""
    if target is None or isinstance(target, Path):
        return False
    lower = str(target).strip().lower()
    return lower.startswith("postgres://") or lower.startswith("postgresql://")


def _ensure_supabase_ssl(dsn: str) -> str:
    """Append sslmode=require for Supabase hosts when sslmode is not already specified."""
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").lower()
    query_pairs = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if ("supabase.co" in host or "supabase.com" in host) and "sslmode" not in query_pairs:
        query_pairs["sslmode"] = "require"
        return urlunparse(parsed._replace(query=urlencode(query_pairs)))
    return dsn


def _qmark_to_pyformat(sql: str) -> str:
    """Convert SQLite '?' placeholders outside single-quoted literals to psycopg '%s'."""
    out: list[str] = []
    in_single = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == "?" and not in_single:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class CompatRow(dict):
    """Dictionary row supporting both column-name lookup (`row['col']`) and positional (`row[0]`)."""

    def __init__(self, data: dict[str, Any]) -> None:
        super().__init__(data)
        self._values = list(data.values())

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class PostgresCompatCursor:
    """Wrapper around psycopg cursor matching sqlite3.Cursor ergonomics (fetchone, fetchall, lastrowid)."""

    def __init__(self, conn: PostgresCompatConnection, cursor: Any) -> None:
        self._conn = conn
        self._cursor = cursor
        self._cached_lastrowid: int | None = None

    def fetchone(self) -> CompatRow | None:
        row = self._cursor.fetchone()
        if row is None:
            return None
        return CompatRow(row)

    def fetchall(self) -> list[CompatRow]:
        rows = self._cursor.fetchall()
        return [CompatRow(r) for r in rows]

    @property
    def lastrowid(self) -> int:
        if self._cached_lastrowid is None:
            row = self._conn._raw.execute("SELECT LASTVAL() AS id").fetchone()
            self._cached_lastrowid = int(row["id"]) if row is not None else 0
        return self._cached_lastrowid


class PostgresCompatConnection:
    """PostgreSQL/psycopg3 connection adapter matching the sqlite3.Connection API used by AIRIS."""

    def __init__(self, dsn: str, schema: str, *, read_only: bool = False) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self.schema = schema
        self.read_only = read_only
        self._raw = psycopg.connect(
            _ensure_supabase_ssl(dsn),
            row_factory=dict_row,
            autocommit=False,
            prepare_threshold=None,
        )
        try:
            self._raw.execute(f"CREATE SCHEMA IF NOT EXISTS {schema};") if not read_only else None
            self._raw.execute(f"SET search_path TO {schema};")
            if read_only:
                self._raw.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY;")
            self._raw.commit()
        except Exception:
            self._raw.rollback()
            self._raw.close()
            raise

    def execute(self, sql: str, params: Sequence[Any] = ()) -> PostgresCompatCursor:
        converted = _qmark_to_pyformat(sql)
        cur = self._raw.execute(converted, tuple(params) if params else None)
        return PostgresCompatCursor(self, cur)

    def executemany(self, sql: str, seq_of_params: Sequence[Sequence[Any]]) -> None:
        if not seq_of_params:
            return
        converted = _qmark_to_pyformat(sql)
        with self._raw.cursor() as cur:
            cur.executemany(converted, [tuple(p) for p in seq_of_params])

    def executescript(self, script: str) -> None:
        self._raw.execute(script)

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        self._raw.close()

    def __enter__(self) -> PostgresCompatConnection:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            self._raw.rollback()
        else:
            self._raw.commit()


DatabaseConnection = sqlite3.Connection | PostgresCompatConnection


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
    """Apply performance and integrity PRAGMAs required for RW SQLite connections."""
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -64000;")


def _apply_ro_pragmas(conn: sqlite3.Connection) -> None:
    """Apply read-only safety and cache PRAGMAs for SQLite."""
    conn.execute("PRAGMA query_only = ON;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -64000;")


def get_meta_value(conn: DatabaseConnection, key: str) -> str | None:
    """Fetch a value from the meta table, returning None if table/key is absent."""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    except Exception as exc:
        raise DataOriginError(f"Database is not properly initialised (meta table missing): {exc}") from exc
    if row is None:
        return None
    return str(row[0])


def validate_data_origin(
    conn: DatabaseConnection,
    expected_origin: DataOrigin | None = None,
) -> DataOrigin:
    """Validate and return the database/schema meta.data_origin stamp."""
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


def assert_origin_compatible(conn: DatabaseConnection, payload_origin: str) -> DataOrigin:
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


def get_period_type(conn: DatabaseConnection) -> PeriodType:
    """Read and validate meta.period_type ('weekly' or 'daily')."""
    period_type = get_meta_value(conn, "period_type")
    if period_type not in VALID_PERIOD_TYPES:
        raise DataOriginError(f"Invalid or missing meta.period_type={period_type!r}.")
    return period_type  # type: ignore[return-value]


def _resolve_target(db_path: Path | str | None, expected_origin: DataOrigin | None) -> Path | str:
    if db_path is not None:
        if isinstance(db_path, Path):
            return db_path
        if is_postgres_dsn(db_path):
            return db_path
        return Path(db_path)
    pg = get_postgres_url()
    if pg:
        return pg
    if expected_origin == "synthetic":
        return DEFAULT_SYNTHETIC_DB
    return DEFAULT_REAL_DB


def get_rw_connection(
    db_path: Path | str | None = None,
    expected_origin: DataOrigin | None = None,
) -> DatabaseConnection:
    """Open a read-write SQLite or Supabase PostgreSQL connection and validate data_origin."""
    target = _resolve_target(db_path, expected_origin)
    if is_postgres_dsn(target):
        origin_for_schema: DataOrigin = expected_origin or "real"
        schema = POSTGRES_SCHEMAS[origin_for_schema]
        conn = PostgresCompatConnection(str(target), schema=schema, read_only=False)
        try:
            if expected_origin is not None:
                validate_data_origin(conn, expected_origin)
        except Exception:
            conn.close()
            raise
        return conn

    path = Path(target)
    if not path.exists():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    if expected_origin is not None:
        _check_path_origin_consistency(path, expected_origin)

    conn_sq = sqlite3.connect(str(path), timeout=30.0)
    conn_sq.row_factory = sqlite3.Row
    try:
        _apply_rw_pragmas(conn_sq)
        if expected_origin is not None:
            validate_data_origin(conn_sq, expected_origin)
    except Exception:
        conn_sq.close()
        raise
    return conn_sq


def get_ro_connection(
    db_path: Path | str | None = None,
    expected_origin: DataOrigin | None = None,
) -> DatabaseConnection:
    """Open a strict read-only SQLite or Supabase PostgreSQL connection and validate data_origin."""
    target = _resolve_target(db_path, expected_origin)
    if is_postgres_dsn(target):
        origin_for_schema: DataOrigin = expected_origin or "real"
        schema = POSTGRES_SCHEMAS[origin_for_schema]
        conn = PostgresCompatConnection(str(target), schema=schema, read_only=True)
        try:
            if expected_origin is not None:
                validate_data_origin(conn, expected_origin)
        except Exception:
            conn.close()
            raise
        return conn

    path = Path(target)
    if not path.exists():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    if expected_origin is not None:
        _check_path_origin_consistency(path, expected_origin)

    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    conn_sq = sqlite3.connect(uri, uri=True, timeout=30.0, check_same_thread=False)
    conn_sq.row_factory = sqlite3.Row
    try:
        _apply_ro_pragmas(conn_sq)
        if expected_origin is not None:
            validate_data_origin(conn_sq, expected_origin)
    except Exception:
        conn_sq.close()
        raise
    return conn_sq


def database_is_initialised(db_path: Path | str | None, origin: DataOrigin) -> bool:
    """Check whether the target SQLite file or Postgres schema already contains a complete dataset."""
    target = _resolve_target(db_path, origin)
    if is_postgres_dsn(target):
        schema = POSTGRES_SCHEMAS[origin]
        try:
            conn = PostgresCompatConnection(str(target), schema=schema, read_only=True)
        except Exception:
            return False
        try:
            val = get_meta_value(conn, "data_origin")
            if val != origin:
                return False
            row = conn.execute("SELECT COUNT(*) AS cnt FROM index_value").fetchone()
            if row is None or int(row[0]) <= 0:
                return False
            if origin == "real":
                # Guard against partial/interrupted seeds where many runs exist but < 2 index periods materialised
                runs_row = conn.execute("SELECT COUNT(*) AS cnt FROM collection_run WHERE status = 'ok'").fetchone()
                periods_row = conn.execute(
                    "SELECT COUNT(DISTINCT period_id) AS cnt FROM index_value WHERE estimator = 'geks_jevons' AND series_type = 'A'"
                ).fetchone()
                ok_runs = int(runs_row[0]) if runs_row is not None else 0
                periods = int(periods_row[0]) if periods_row is not None else 0
                if ok_runs >= 5 and periods < 2:
                    return False
            return True
        except Exception:
            return False
        finally:
            conn.close()

    path = Path(target)
    return path.exists()


def init_database(
    db_path: Path | str | None = None,
    data_origin: DataOrigin = "real",
    period_type: PeriodType | None = None,
    overwrite: bool = False,
) -> Path | str:
    """Initialise a SQLite database or Supabase PostgreSQL schema with the full schema and origin stamp."""
    if data_origin not in VALID_ORIGINS:
        raise DataOriginError(f"Invalid data_origin={data_origin!r}; must be 'real' or 'synthetic'.")

    resolved_period_type: PeriodType = period_type or ("weekly" if data_origin == "real" else "daily")
    if resolved_period_type not in VALID_PERIOD_TYPES:
        raise ValueError(f"Invalid period_type={resolved_period_type!r}; must be 'weekly' or 'daily'.")

    target = _resolve_target(db_path, data_origin)
    if is_postgres_dsn(target):
        schema = POSTGRES_SCHEMAS[data_origin]
        schema_sql = POSTGRES_SCHEMA_PATH.read_text(encoding="utf-8")
        conn = PostgresCompatConnection(str(target), schema=schema, read_only=False)
        try:
            with conn:
                if overwrite:
                    conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE;")
                    conn.execute(f"CREATE SCHEMA {schema};")
                    conn.execute(f"SET search_path TO {schema};")
                conn.executescript(schema_sql)
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('data_origin', ?) ON CONFLICT (key) DO NOTHING",
                    (data_origin,),
                )
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('schema_version', ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                    (SCHEMA_VERSION,),
                )
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('period_type', ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                    (resolved_period_type,),
                )
            validate_data_origin(conn, data_origin)
        finally:
            conn.close()
        return str(target)

    path = Path(target)
    _check_path_origin_consistency(path, data_origin)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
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
    conn_sq = sqlite3.connect(str(path), timeout=30.0)
    conn_sq.row_factory = sqlite3.Row
    try:
        _apply_rw_pragmas(conn_sq)
        conn_sq.executescript(schema_sql)
        with conn_sq:
            conn_sq.execute(
                "INSERT INTO meta (key, value) VALUES ('data_origin', ?) ON CONFLICT (key) DO NOTHING",
                (data_origin,),
            )
            conn_sq.execute(
                "INSERT INTO meta (key, value) VALUES ('schema_version', ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (SCHEMA_VERSION,),
            )
            conn_sq.execute(
                "INSERT INTO meta (key, value) VALUES ('period_type', ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (resolved_period_type,),
            )
        validate_data_origin(conn_sq, data_origin)
    finally:
        conn_sq.close()

    return path
