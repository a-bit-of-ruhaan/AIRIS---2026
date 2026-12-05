"""Collection runner, canary verification, live HTTP fetcher, and quote ingestion."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlparse

import httpx

from collect.politeness import HostRateLimiter, RobotsPolicyChecker, log_request
from db.connection import assert_origin_compatible
from frame.query_gen import QuerySpec


@dataclass(frozen=True, slots=True)
class RawQuoteRecord:
    """Validated payload ready for append-only insertion into raw_quote."""

    source: str
    collected_at: str
    collection_date: str
    origin: str
    destination: str
    departure_date: str
    horizon_days: int
    raw_json: dict[str, Any]
    parsed_fields_json: dict[str, Any]


def evaluate_canary(
    quotes_captured: int,
    expected_min: int,
    expected_max: int,
    *,
    blocked_responses: int = 0,
) -> tuple[str, str]:
    """Evaluate canary quote-volume bounds and return (run_status, canary_result)."""
    if blocked_responses > 0 and quotes_captured == 0:
        return (
            "blocked",
            f"FAIL (0 quotes; {blocked_responses} blocked HTTP responses — circuit breaker halted)",
        )
    if quotes_captured == 0:
        return ("failed", f"FAIL (0 quotes captured; expected [{expected_min}, {expected_max}])")
    if quotes_captured < expected_min:
        return (
            "degraded",
            f"FAIL ({quotes_captured} < expected_min {expected_min}) — EXCLUDED",
        )
    if expected_max > 0 and quotes_captured > expected_max * 2:
        return (
            "degraded",
            f"WARN ({quotes_captured} > 2x expected_max {expected_max}) — EXCLUDED",
        )
    return ("ok", f"PASS ({quotes_captured} within [{expected_min}, {expected_max}])")


def record_collection_run(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    source: str,
    started_at: str,
    ended_at: str | None,
    queries_sent: int,
    quotes_captured: int,
    expected_min: int,
    expected_max: int,
    status: str,
    canary_result: str,
    error_message: str | None = None,
) -> None:
    """Insert or update a collection_run audit record without deleting referenced rows."""
    conn.execute(
        """
        INSERT INTO collection_run (
            run_id, source, started_at, ended_at, queries_sent,
            quotes_captured, expected_min, expected_max, status,
            canary_result, error_message
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(run_id) DO UPDATE SET
            ended_at = excluded.ended_at,
            queries_sent = excluded.queries_sent,
            quotes_captured = excluded.quotes_captured,
            expected_min = excluded.expected_min,
            expected_max = excluded.expected_max,
            status = excluded.status,
            canary_result = excluded.canary_result,
            error_message = excluded.error_message
        """,
        (
            run_id,
            source,
            started_at,
            ended_at,
            queries_sent,
            quotes_captured,
            expected_min,
            expected_max,
            status,
            canary_result,
            error_message,
        ),
    )


def record_source_status(
    conn: Any,
    *,
    status_date: str,
    source: str,
    status: str,
    details: str | None = None,
) -> None:
    """Persist daily source health status ('working', 'blocked', 'degraded')."""
    conn.execute(
        """
        INSERT INTO source_status (status_date, source, status, details)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(status_date, source) DO UPDATE SET
            status = excluded.status,
            details = excluded.details
        """,
        (status_date, source, status, details),
    )


def append_raw_quotes(
    conn: Any,
    *,
    run_id: str,
    quotes: Sequence[RawQuoteRecord],
    payload_origin: str = "real",
) -> list[int]:
    """Append immutable raw_quote rows in batch after verifying origin compatibility."""
    assert_origin_compatible(conn, payload_origin)
    if not quotes:
        return []
    params = [
        (
            run_id,
            q.source,
            q.collected_at,
            q.collection_date,
            q.origin,
            q.destination,
            q.departure_date,
            q.horizon_days,
            json.dumps(q.raw_json, sort_keys=True),
            json.dumps(q.parsed_fields_json, sort_keys=True),
        )
        for q in quotes
    ]
    conn.executemany(
        """
        INSERT INTO raw_quote (
            run_id, source, collected_at, collection_date,
            origin, destination, departure_date, horizon_days,
            raw_json, parsed_fields_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        params,
    )
    rows = conn.execute(
        "SELECT raw_id FROM raw_quote WHERE run_id = ? ORDER BY raw_id ASC",
        (run_id,),
    ).fetchall()
    return [int(r[0]) for r in rows]


def parse_quote_payload(raw_item: dict[str, Any], fallback_source: str | None = None) -> RawQuoteRecord:
    """Extract standardised RawQuoteRecord fields from a raw fare JSON object."""
    base_fare = float(raw_item.get("base_fare") or 0.0)
    total_fare = float(raw_item.get("total_fare") or raw_item.get("price_used") or 0.0)
    taxes = raw_item.get("taxes")
    if taxes is None and isinstance(raw_item.get("taxes_and_fees"), dict):
        taxes = sum(float(v) for v in raw_item["taxes_and_fees"].values())
    elif taxes is None:
        taxes = max(0.0, total_fare - base_fare)

    fare_basis = raw_item.get("fare_basis")
    rbd = raw_item.get("rbd")
    if fare_basis:
        identity_method = "fare_basis"
    elif rbd:
        identity_method = "rbd"
    else:
        identity_method = "surrogate"

    parsed_fields = {
        "carrier": str(raw_item.get("carrier") or "UNK"),
        "cabin": str(raw_item.get("cabin") or "Economy"),
        "fare_basis": fare_basis,
        "rbd": rbd,
        "identity_method": identity_method,
        "departure_window": str(raw_item.get("departure_window") or "ANY"),
        "nonstop": bool(raw_item.get("nonstop", True)),
        "base_fare": round(base_fare, 2),
        "taxes": round(float(taxes), 2),
        "total_fare": round(total_fare, 2),
    }

    collected_at = str(
        raw_item.get("collected_at")
        or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    )
    collection_date = str(raw_item.get("collection_date") or collected_at[:10])
    source = str(raw_item.get("source") or fallback_source or "configured_feed")

    return RawQuoteRecord(
        source=source,
        collected_at=collected_at,
        collection_date=collection_date,
        origin=str(raw_item["origin"]),
        destination=str(raw_item["destination"]),
        departure_date=str(raw_item["departure_date"]),
        horizon_days=int(raw_item["horizon_days"]),
        raw_json=raw_item,
        parsed_fields_json=parsed_fields,
    )


def collect_from_http_endpoint(
    conn: sqlite3.Connection,
    *,
    source: str,
    endpoint_template: str,
    specs: Sequence[QuerySpec],
    run_id: str,
    expected_min: int,
    expected_max: int,
    sleep_enabled: bool = True,
) -> str:
    """Polite HTTP collector for configured JSON fare feeds, halting cleanly on 403/429."""
    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    checker = RobotsPolicyChecker()
    limiter = HostRateLimiter()
    captured: list[RawQuoteRecord] = []
    queries_sent = 0
    blocked_count = 0
    error_message: str | None = None

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source=source,
            started_at=started_at,
            ended_at=None,
            queries_sent=0,
            quotes_captured=0,
            expected_min=expected_min,
            expected_max=expected_max,
            status="ok",
            canary_result="pending",
        )

    with httpx.Client(headers={"User-Agent": checker.user_agent}, timeout=10.0) as client:
        for spec in specs:
            url = endpoint_template.format(
                origin=spec.origin,
                destination=spec.destination,
                departure_date=spec.departure_date.isoformat(),
                horizon_days=spec.horizon_days,
            )
            parsed = urlparse(url)
            host = parsed.netloc
            robots = checker.check_url(url, client=client)
            logged_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

            if not robots.allowed:
                log_request(
                    conn,
                    run_id=run_id,
                    host=host,
                    url_path=parsed.path or "/",
                    robots_allowed=False,
                    request_succeeded=False,
                    http_status=None,
                    delay_sec=0.0,
                    robots_directives=robots.directives,
                    host_req_rate=0.0,
                    logged_at=logged_at,
                )
                continue

            req_rate = limiter.wait_if_needed(host, robots.crawl_delay, sleep_enabled=sleep_enabled)
            queries_sent += 1
            try:
                resp = client.get(url)
                if resp.status_code in (403, 429):
                    blocked_count += 1
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=parsed.path or "/",
                        robots_allowed=True,
                        request_succeeded=False,
                        http_status=resp.status_code,
                        delay_sec=robots.crawl_delay,
                        robots_directives=robots.directives,
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
                    error_message = f"Upstream returned HTTP {resp.status_code}; halted cleanly by circuit breaker."
                    break

                if resp.status_code == 200:
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=parsed.path or "/",
                        robots_allowed=True,
                        request_succeeded=True,
                        http_status=200,
                        delay_sec=robots.crawl_delay,
                        robots_directives=robots.directives,
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
                    payload = resp.json()
                    items = payload if isinstance(payload, list) else payload.get("quotes", [])
                    for item in items:
                        item.setdefault("origin", spec.origin)
                        item.setdefault("destination", spec.destination)
                        item.setdefault("departure_date", spec.departure_date.isoformat())
                        item.setdefault("horizon_days", spec.horizon_days)
                        item.setdefault("collection_date", spec.collection_date.isoformat())
                        captured.append(parse_quote_payload(item, fallback_source=source))
                else:
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=parsed.path or "/",
                        robots_allowed=True,
                        request_succeeded=False,
                        http_status=resp.status_code,
                        delay_sec=robots.crawl_delay,
                        robots_directives=robots.directives,
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
            except httpx.HTTPError as exc:
                error_message = str(exc)
                log_request(
                    conn,
                    run_id=run_id,
                    host=host,
                    url_path=parsed.path or "/",
                    robots_allowed=True,
                    request_succeeded=False,
                    http_status=None,
                    delay_sec=robots.crawl_delay,
                    robots_directives=robots.directives,
                    host_req_rate=req_rate,
                    logged_at=logged_at,
                )

    ended_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    status, canary_result = evaluate_canary(
        len(captured), expected_min, expected_max, blocked_responses=blocked_count
    )
    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source=source,
            started_at=started_at,
            ended_at=ended_at,
            queries_sent=queries_sent,
            quotes_captured=len(captured),
            expected_min=expected_min,
            expected_max=expected_max,
            status=status,
            canary_result=canary_result,
            error_message=error_message,
        )
        if captured:
            append_raw_quotes(conn, run_id=run_id, quotes=captured, payload_origin="real")
        status_date = specs[0].collection_date.isoformat() if specs else date.today().isoformat()
        daily_status = "working" if status == "ok" else ("blocked" if status == "blocked" else "degraded")
        record_source_status(
            conn,
            status_date=status_date,
            source=source,
            status=daily_status,
            details=canary_result,
        )
    return status


def ingest_json_feed(conn: sqlite3.Connection, feed_path: Path, run_id: str | None = None) -> int:
    """Ingest a JSON list of fare quotes through the immutable raw_quote layer."""
    raw_list = json.loads(feed_path.read_text(encoding="utf-8"))
    if not isinstance(raw_list, list):
        raise ValueError("Feed file must contain a JSON array of fare quote objects.")
    records = [parse_quote_payload(item) for item in raw_list]
    if not records:
        return 0
    resolved_run = run_id or f"run_ingest_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    source = records[0].source
    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    status, canary_result = evaluate_canary(len(records), 1, max(len(records) * 2, 100))
    with conn:
        record_collection_run(
            conn,
            run_id=resolved_run,
            source=source,
            started_at=now_iso,
            ended_at=now_iso,
            queries_sent=len(records),
            quotes_captured=len(records),
            expected_min=1,
            expected_max=max(len(records) * 2, 100),
            status=status,
            canary_result=canary_result,
        )
        append_raw_quotes(conn, run_id=resolved_run, quotes=records, payload_origin="real")
        record_source_status(
            conn,
            status_date=records[0].collection_date,
            source=source,
            status="working",
            details=f"Ingested {len(records)} quotes from {feed_path.name}",
        )
    return len(records)
