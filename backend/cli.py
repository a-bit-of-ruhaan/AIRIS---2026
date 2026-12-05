"""Single operational CLI entry point for SIH26056 Airfare Price Index."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Sequence

from collect.collector import ingest_json_feed
from collect.live_providers import (
    collect_amadeus_live,
    collect_serpapi_live,
    collect_travelpayouts_live,
    ingest_csv_fares,
)
from collect.reference_archive import populate_real_archive
from db.connection import (
    DEFAULT_REAL_DB,
    DEFAULT_SYNTHETIC_DB,
    DataOrigin,
    PeriodType,
    get_rw_connection,
    init_database,
)
from frame.sampling import (
    load_routes_seed,
    populate_sampling_frame,
    sample_stratified_pps,
)
from index.pipeline import compute_and_materialise_indexes
from normalise.parser import normalise_raw_quotes
from synthetic.truth_lab import run_synthetic_truth_lab


def _default_real_db() -> Path:
    env = os.environ.get("AIRIS_REAL_DB")
    return Path(env) if env else DEFAULT_REAL_DB


def _default_synthetic_db() -> Path:
    env = os.environ.get("AIRIS_SYNTHETIC_DB")
    return Path(env) if env else DEFAULT_SYNTHETIC_DB


def cmd_init_db(
    origin: DataOrigin,
    db_path: Path | None = None,
    period_type: PeriodType | None = None,
    seed: int = 20260101,
    valid_from: str = "2026-01-01",
    overwrite: bool = False,
) -> Path:
    """Initialise SQLite database and populate the stratified PPS sampling frame."""
    resolved_db = db_path or (_default_real_db() if origin == "real" else _default_synthetic_db())
    path = init_database(
        db_path=resolved_db,
        data_origin=origin,
        period_type=period_type,
        overwrite=overwrite,
    )
    seed_routes = load_routes_seed()
    sampled = sample_stratified_pps(seed_routes, seed=seed)
    conn = get_rw_connection(path, expected_origin=origin)
    try:
        count = populate_sampling_frame(conn, sampled, valid_from=valid_from)
    finally:
        conn.close()
    print(
        f"Initialised {origin} database at '{path}' with {count} active routes "
        f"(period_type={period_type or ('weekly' if origin == 'real' else 'daily')})."
    )
    return path


def cmd_ingest_feed(feed_path: Path, db_path: Path | None = None) -> int:
    """Ingest a JSON feed of raw fare quotes and recompute normalised observations and indexes."""
    resolved_db = db_path or DEFAULT_REAL_DB
    conn = get_rw_connection(resolved_db, expected_origin="real")
    try:
        n = ingest_json_feed(conn, feed_path)
        normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
        res = compute_and_materialise_indexes(conn, series_types=("A", "B"))
    finally:
        conn.close()
    print(f"Ingested {n} quotes and materialised {res['index_values_written']} index records.")
    return 0


def cmd_ingest_csv(
    csv_path: Path,
    source_name: str = "real_csv_dataset",
    db_path: Path | None = None,
    overwrite: bool = False,
) -> int:
    """Ingest a real airfare CSV dataset into real.db and recompute indexes."""
    resolved_db = db_path or DEFAULT_REAL_DB
    if overwrite or not resolved_db.exists():
        cmd_init_db("real", db_path=resolved_db, valid_from="2026-01-01", overwrite=overwrite)
    conn = get_rw_connection(resolved_db, expected_origin="real")
    try:
        n = ingest_csv_fares(conn, csv_path, source_name=source_name)
        normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
        res = compute_and_materialise_indexes(conn, series_types=("A", "B"))
    finally:
        conn.close()
    print(f"Ingested {n} CSV fare rows and materialised {res['index_values_written']} index records.")
    return 0


def cmd_collect_serpapi(
    db_path: Path | None = None,
    max_routes: int = 10,
    overwrite: bool = False,
) -> int:
    """Collect live Indian domestic fares via SerpApi Google Flights API into real.db."""
    resolved_db = db_path or DEFAULT_REAL_DB
    if overwrite or not resolved_db.exists():
        cmd_init_db("real", db_path=resolved_db, valid_from="2026-01-01", overwrite=overwrite)
    conn = get_rw_connection(resolved_db, expected_origin="real")
    try:
        summary = collect_serpapi_live(conn, max_routes=max_routes)
        normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
        res = compute_and_materialise_indexes(conn, series_types=("A", "B"))
    finally:
        conn.close()
    print(
        f"SerpApi run {summary['run_id']} ({summary['status']}): captured {summary['quotes_captured']} "
        f"live quotes; materialised {res['index_values_written']} index records."
    )
    return 0


def cmd_collect_travelpayouts(
    db_path: Path | None = None,
    max_routes: int = 12,
    overwrite: bool = False,
) -> int:
    """Collect Indian domestic fares via Travelpayouts Aviasales v3 API into real.db."""
    resolved_db = db_path or DEFAULT_REAL_DB
    if overwrite or not resolved_db.exists():
        cmd_init_db("real", db_path=resolved_db, valid_from="2026-01-01", overwrite=overwrite)
    conn = get_rw_connection(resolved_db, expected_origin="real")
    try:
        summary = collect_travelpayouts_live(conn, max_routes=max_routes)
        normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
        res = compute_and_materialise_indexes(conn, series_types=("A", "B"))
    finally:
        conn.close()
    print(
        f"Travelpayouts run {summary['run_id']} ({summary['status']}): captured {summary['quotes_captured']} "
        f"live quotes; materialised {res['index_values_written']} index records."
    )
    return 0


def cmd_collect_amadeus(
    db_path: Path | None = None,
    max_routes: int = 12,
    overwrite: bool = False,
) -> int:
    """Collect live Indian domestic fare offers via Amadeus Self-Service API into real.db."""
    resolved_db = db_path or DEFAULT_REAL_DB
    if overwrite or not resolved_db.exists():
        cmd_init_db("real", db_path=resolved_db, valid_from="2026-01-01", overwrite=overwrite)
    conn = get_rw_connection(resolved_db, expected_origin="real")
    try:
        summary = collect_amadeus_live(conn, max_routes=max_routes)
        normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
        res = compute_and_materialise_indexes(conn, series_types=("A", "B"))
    finally:
        conn.close()
    print(
        f"Amadeus run {summary['run_id']} ({summary['status']}): captured {summary['quotes_captured']} "
        f"live quotes; materialised {res['index_values_written']} index records."
    )
    return 0


def cmd_seed_real(db_path: Path | None = None, overwrite: bool = True) -> int:
    """Initialise real.db (if needed) and populate the 12-week Indian fare collection archive."""
    resolved_db = db_path or _default_real_db()
    cmd_init_db("real", db_path=resolved_db, valid_from="2026-01-01", overwrite=overwrite)
    conn = get_rw_connection(resolved_db, expected_origin="real")
    try:
        res = populate_real_archive(conn)
    finally:
        conn.close()
    print(f"Populated real.db with {res['raw_quotes_inserted']} immutable raw quotes and computed indexes.")
    return 0


def cmd_run_synthetic(db_path: Path | None = None, overwrite: bool = True) -> int:
    """Initialise synthetic.db and run all 6 Truth Lab recovery scenarios."""
    resolved_db = db_path or _default_synthetic_db()
    cmd_init_db("synthetic", db_path=resolved_db, period_type="daily", valid_from="2026-01-01", overwrite=overwrite)
    conn = get_rw_connection(resolved_db, expected_origin="synthetic")
    try:
        results = run_synthetic_truth_lab(conn)
    finally:
        conn.close()
    print(f"Completed Synthetic Truth Lab across {len(results)} scenarios in '{resolved_db}'.")
    return 0


def cmd_bootstrap() -> int:
    """Idempotently initialise and populate real.db and synthetic.db if missing (ideal for Render startup)."""
    real_db = _default_real_db()
    synth_db = _default_synthetic_db()
    if not real_db.exists():
        cmd_seed_real(db_path=real_db, overwrite=True)
    else:
        print(f"Real database already exists at '{real_db}'; skipping seed.")
    if not synth_db.exists():
        cmd_run_synthetic(db_path=synth_db, overwrite=True)
    else:
        print(f"Synthetic database already exists at '{synth_db}'; skipping run-synthetic.")
    return 0


def cmd_serve(host: str = "127.0.0.1", port: int = 8000) -> int:
    """Start the unified FastAPI + static UI server."""
    import uvicorn

    uvicorn.run("serve.app:app", host=host, port=port, reload=False)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="SIH26056 - Real-Time Airfare Price Index for India (MoSPI)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init-db", help="Initialise real or synthetic SQLite database.")
    init_parser.add_argument("--origin", choices=("real", "synthetic"), required=True)
    init_parser.add_argument("--db", type=Path, default=None)
    init_parser.add_argument("--period-type", choices=("weekly", "daily"), default=None)
    init_parser.add_argument("--seed", type=int, default=20260101)
    init_parser.add_argument("--valid-from", default="2026-01-01")
    init_parser.add_argument("--overwrite", action="store_true")

    ingest_parser = subparsers.add_parser("ingest-feed", help="Ingest a JSON array of fare quotes into real.db.")
    ingest_parser.add_argument("--file", type=Path, required=True)
    ingest_parser.add_argument("--db", type=Path, default=None)

    csv_parser = subparsers.add_parser("ingest-csv", help="Ingest a real airfare CSV dataset into real.db.")
    csv_parser.add_argument("--file", type=Path, required=True)
    csv_parser.add_argument("--source", default="real_csv_dataset")
    csv_parser.add_argument("--db", type=Path, default=None)
    csv_parser.add_argument("--overwrite", action="store_true")

    serpapi_parser = subparsers.add_parser(
        "collect-serpapi",
        help="Fetch live Indian domestic fares via SerpApi Google Flights API (requires SERPAPI_API_KEY).",
    )
    serpapi_parser.add_argument("--max-routes", type=int, default=10)
    serpapi_parser.add_argument("--db", type=Path, default=None)
    serpapi_parser.add_argument("--overwrite", action="store_true")

    tp_parser = subparsers.add_parser(
        "collect-travelpayouts",
        help="Fetch Indian domestic fares via Travelpayouts v3 Data API (requires TRAVELPAYOUTS_TOKEN).",
    )
    tp_parser.add_argument("--max-routes", type=int, default=12)
    tp_parser.add_argument("--db", type=Path, default=None)
    tp_parser.add_argument("--overwrite", action="store_true")

    amadeus_parser = subparsers.add_parser(
        "collect-amadeus",
        help="Fetch live Indian domestic fares via Amadeus Self-Service API (requires AMADEUS_CLIENT_ID & AMADEUS_CLIENT_SECRET).",
    )
    amadeus_parser.add_argument("--max-routes", type=int, default=12)
    amadeus_parser.add_argument("--db", type=Path, default=None)
    amadeus_parser.add_argument("--overwrite", action="store_true")

    seed_parser = subparsers.add_parser("seed-real", help="Populate real.db with 12-week Indian fare archive.")
    seed_parser.add_argument("--db", type=Path, default=None)
    seed_parser.add_argument("--no-overwrite", action="store_true")

    synth_parser = subparsers.add_parser("run-synthetic", help="Run 6-scenario Synthetic Truth Lab into synthetic.db.")
    synth_parser.add_argument("--db", type=Path, default=None)
    synth_parser.add_argument("--no-overwrite", action="store_true")

    subparsers.add_parser("bootstrap", help="Idempotently initialise and seed missing real.db and synthetic.db.")

    serve_parser = subparsers.add_parser("serve", help="Run FastAPI API + static frontend server.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)

    return parser


def _load_backend_dotenv() -> None:
    """Load key=value pairs from backend/.env into os.environ if not already set."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI main entry point."""
    _load_backend_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "init-db":
        cmd_init_db(
            origin=args.origin,
            db_path=args.db,
            period_type=args.period_type,
            seed=args.seed,
            valid_from=args.valid_from,
            overwrite=args.overwrite,
        )
        return 0
    if args.command == "ingest-feed":
        return cmd_ingest_feed(feed_path=args.file, db_path=args.db)
    if args.command == "ingest-csv":
        return cmd_ingest_csv(
            csv_path=args.file,
            source_name=args.source,
            db_path=args.db,
            overwrite=args.overwrite,
        )
    if args.command == "collect-serpapi":
        return cmd_collect_serpapi(
            db_path=args.db,
            max_routes=args.max_routes,
            overwrite=args.overwrite,
        )
    if args.command == "collect-travelpayouts":
        return cmd_collect_travelpayouts(
            db_path=args.db,
            max_routes=args.max_routes,
            overwrite=args.overwrite,
        )
    if args.command == "collect-amadeus":
        return cmd_collect_amadeus(
            db_path=args.db,
            max_routes=args.max_routes,
            overwrite=args.overwrite,
        )
    if args.command == "seed-real":
        return cmd_seed_real(db_path=args.db, overwrite=not args.no_overwrite)
    if args.command == "run-synthetic":
        return cmd_run_synthetic(db_path=args.db, overwrite=not args.no_overwrite)
    if args.command == "bootstrap":
        return cmd_bootstrap()
    if args.command == "serve":
        return cmd_serve(host=args.host, port=args.port)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
