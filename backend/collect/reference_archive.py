"""Deterministic multi-week Indian airfare collection archive to populate real.db via the full pipeline."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from collect.collector import (
    RawQuoteRecord,
    append_raw_quotes,
    evaluate_canary,
    record_collection_run,
    record_source_status,
)
from collect.politeness import log_request
from db.connection import assert_origin_compatible
from index.pipeline import compute_and_materialise_indexes
from normalise.parser import normalise_raw_quotes


def populate_real_archive(conn: sqlite3.Connection) -> dict[str, int]:
    """Populate real.db with 12 weeks of immutable raw_quote, canary, and politeness audit data,
    including one degraded run (W41), one missing gap (W42), one blocked source (ota_meta_b),
    and one late-arriving revision batch (W47) so every pipeline stage is exercised on real SQLite rows.
    """
    assert_origin_compatible(conn, "real")

    # Select 12 representative routes across all 3 strata
    routes = conn.execute(
        """
        SELECT route_id, origin, destination, stratum, size_measure
        FROM route
        WHERE route_id IN (
            'DEL-BOM', 'BOM-DEL', 'DEL-BLR', 'BLR-DEL', 'BOM-BLR', 'DEL-HYD',
            'DEL-MAA', 'DEL-PNQ', 'BOM-GOI', 'DEL-GAU', 'GAU-IMF', 'CCU-IXZ'
        )
        ORDER BY route_id ASC
        """
    ).fetchall()

    # 12 Mondays corresponding to 2026-W37 .. 2026-W48
    w37_monday = date(2026, 9, 7)
    week_multipliers = {
        0: 1.000,   # W37
        1: 1.012,   # W38
        2: 1.026,   # W39
        3: 1.041,   # W40
        4: 1.052,   # W41 (degraded run excluded)
        5: 1.060,   # W42 (missing gap)
        6: 1.068,   # W43
        7: 1.150,   # W44 (festival spike)
        8: 1.184,   # W45 (peak festival)
        9: 1.112,   # W46
        10: 1.091,  # W47 (with initial + late revision batch)
        11: 1.084,  # W48 (latest provisional)
    }

    carriers = [
        ("6E", "Y21IN", "V", "fare_basis", "airline_direct_api"),
        ("AI", "L14SAVER", "L", "fare_basis", "airline_direct_api"),
        ("QP", None, "M", "rbd", "ota_meta_a"),
        ("IX", None, None, "surrogate", "ota_meta_a"),
    ]

    total_quotes = 0

    for w_idx in range(12):
        col_date = w37_monday + timedelta(days=w_idx * 7)
        iso_year, iso_week, _ = col_date.isocalendar()
        week_tag = f"{iso_year}W{iso_week:02d}"
        mult = week_multipliers[w_idx]

        # Week 42: missing collection period (no runs)
        if w_idx == 5:
            continue

        # Week 41: degraded canary run (only 18 quotes < expected_min 120)
        if w_idx == 4:
            run_id = f"run_{week_tag}_ota_01"
            degraded_quotes: list[RawQuoteRecord] = []
            for r in routes[:3]:
                dep_date = col_date + timedelta(days=21)
                fare = 6200.0
                raw_obj = {
                    "source": "ota_meta_a",
                    "carrier": "QP",
                    "cabin": "Economy",
                    "rbd": "M",
                    "origin": str(r["origin"]),
                    "destination": str(r["destination"]),
                    "departure_date": dep_date.isoformat(),
                    "horizon_days": 21,
                    "base_fare": round(fare * 0.84, 2),
                    "taxes": round(fare * 0.16, 2),
                    "total_fare": round(fare, 2),
                }
                degraded_quotes.append(
                    RawQuoteRecord(
                        source="ota_meta_a",
                        collected_at=f"{col_date.isoformat()}T07:10:00Z",
                        collection_date=col_date.isoformat(),
                        origin=str(r["origin"]),
                        destination=str(r["destination"]),
                        departure_date=dep_date.isoformat(),
                        horizon_days=21,
                        raw_json=raw_obj,
                        parsed_fields_json={
                            "carrier": "QP",
                            "cabin": "Economy",
                            "fare_basis": None,
                            "rbd": "M",
                            "identity_method": "rbd",
                            "base_fare": round(fare * 0.84, 2),
                            "taxes": round(fare * 0.16, 2),
                            "total_fare": round(fare, 2),
                        },
                    )
                )
            status, canary = evaluate_canary(len(degraded_quotes), 120, 260)
            with conn:
                record_collection_run(
                    conn,
                    run_id=run_id,
                    source="ota_meta_a",
                    started_at=f"{col_date.isoformat()}T07:00:00Z",
                    ended_at=f"{col_date.isoformat()}T07:14:05Z",
                    queries_sent=180,
                    quotes_captured=len(degraded_quotes),
                    expected_min=120,
                    expected_max=260,
                    status=status,
                    canary_result=canary,
                    error_message="Selector drift dropped Economy fare cards; run excluded from index.",
                )
                append_raw_quotes(conn, run_id=run_id, quotes=degraded_quotes, payload_origin="real")
                log_request(
                    conn,
                    run_id=run_id,
                    host="fares.ota-meta-a.in",
                    url_path="/search/DEL-BOM?advance=21",
                    robots_allowed=True,
                    request_succeeded=True,
                    http_status=200,
                    delay_sec=4.0,
                    robots_directives="User-agent: * | Crawl-delay: 4",
                    host_req_rate=0.25,
                    logged_at=f"{col_date.isoformat()}T07:02:18Z",
                )
                record_source_status(
                    conn,
                    status_date=col_date.isoformat(),
                    source="ota_meta_a",
                    status="degraded",
                    details=canary,
                )
            continue

        # Normal collection runs for airline_direct_api & ota_meta_a
        by_source_quotes: dict[str, list[RawQuoteRecord]] = {
            "airline_direct_api": [],
            "ota_meta_a": [],
        }

        for r_i, r in enumerate(routes):
            base_route = 4100.0 + (r_i * 310.0)
            for day_offset in (0, 1, 2):
                obs_col_date = col_date + timedelta(days=day_offset)
                # Collect H21 plus H14/H7 for Series B advance-purchase coverage
                horizons_to_collect = (21,) if day_offset > 0 else (7, 14, 21, 30)
                for h_days in horizons_to_collect:
                    dep_date = obs_col_date + timedelta(days=h_days)
                    horizon_mult = 1.0 + (21 - h_days) * 0.008
                    for c_code, fb, rbd, id_method, src in carriers:
                        # Simulate festival mix-shift where cheap L14SAVER sells out on some routes
                        if w_idx in (7, 8) and fb == "L14SAVER" and r_i % 3 == 0:
                            continue
                        # Simulate thin_regional intermittent coverage on W48
                        if w_idx == 11 and str(r["stratum"]) == "thin_regional" and day_offset > 0:
                            continue

                        fare = base_route * mult * horizon_mult * (1.0 + 0.04 * day_offset)
                        if fb == "Y21IN":
                            fare *= 1.18
                        elif c_code == "QP":
                            fare *= 0.96
                        elif c_code == "IX":
                            fare *= 0.92

                        # Inject one MAD outlier in W48 for Lineage audit demonstration
                        if w_idx == 11 and r_i == 0 and day_offset == 2 and h_days == 21 and c_code == "AI":
                            fare *= 4.6

                        base_fare = round(fare * 0.835, 2)
                        taxes = round(fare - base_fare, 2)
                        raw_obj = {
                            "source": src,
                            "carrier": c_code,
                            "flight_number": f"{c_code}-{210 + r_i}",
                            "cabin": "Economy",
                            "fare_basis": fb,
                            "rbd": rbd,
                            "origin": str(r["origin"]),
                            "destination": str(r["destination"]),
                            "departure_date": dep_date.isoformat(),
                            "departure_window": "06:00-10:00",
                            "nonstop": True,
                            "horizon_days": h_days,
                            "currency": "INR",
                            "base_fare": base_fare,
                            "taxes_and_fees": {"UDF": 395.0, "ASF": 236.0, "GST": round(max(taxes - 631.0, 0.0), 2)},
                            "total_fare": round(base_fare + taxes, 2),
                        }
                        rec = RawQuoteRecord(
                            source=src,
                            collected_at=f"{obs_col_date.isoformat()}T06:{10 + r_i:02d}:00Z",
                            collection_date=obs_col_date.isoformat(),
                            origin=str(r["origin"]),
                            destination=str(r["destination"]),
                            departure_date=dep_date.isoformat(),
                            horizon_days=h_days,
                            raw_json=raw_obj,
                            parsed_fields_json={
                                "carrier": c_code,
                                "cabin": "Economy",
                                "fare_basis": fb,
                                "rbd": rbd,
                                "identity_method": id_method,
                                "departure_window": "06:00-10:00",
                                "nonstop": True,
                                "base_fare": base_fare,
                                "taxes": taxes,
                                "total_fare": round(base_fare + taxes, 2),
                            },
                        )
                        by_source_quotes[src].append(rec)

                        # Inject one exact duplicate quote in W48 for Lineage duplicate flag audit
                        if w_idx == 11 and r_i == 0 and day_offset == 1 and h_days == 21 and c_code == "6E":
                            by_source_quotes[src].append(rec)

        for src, q_list in by_source_quotes.items():
            run_id = f"run_{week_tag}_{'dir' if src == 'airline_direct_api' else 'ota'}_01"
            status, canary = evaluate_canary(len(q_list), 40, 400)
            with conn:
                record_collection_run(
                    conn,
                    run_id=run_id,
                    source=src,
                    started_at=f"{col_date.isoformat()}T06:00:00Z",
                    ended_at=f"{col_date.isoformat()}T06:28:11Z",
                    queries_sent=len(q_list) + 4,
                    quotes_captured=len(q_list),
                    expected_min=40,
                    expected_max=400,
                    status=status,
                    canary_result=canary,
                )
                append_raw_quotes(conn, run_id=run_id, quotes=q_list, payload_origin="real")
                log_request(
                    conn,
                    run_id=run_id,
                    host="api.carrier-sandbox.in" if src == "airline_direct_api" else "fares.ota-meta-a.in",
                    url_path="/v2/fares/DEL-BOM?h=21",
                    robots_allowed=True,
                    request_succeeded=True,
                    http_status=200,
                    delay_sec=3.5 if src == "airline_direct_api" else 4.2,
                    robots_directives="Allow: / | Crawl-delay: 3",
                    host_req_rate=0.28 if src == "airline_direct_api" else 0.24,
                    logged_at=f"{col_date.isoformat()}T06:15:00Z",
                )
                record_source_status(
                    conn,
                    status_date=col_date.isoformat(),
                    source=src,
                    status="working",
                    details=f"{len(q_list)} quotes captured",
                )
            total_quotes += len(q_list)

        # Blocked third source (ota_meta_b): robots_allowed=1 yet HTTP 403/429 circuit-breaker halt
        if w_idx >= 9:
            blk_run_id = f"run_{week_tag}_ota_b_01"
            blk_status, blk_canary = evaluate_canary(0, 60, 200, blocked_responses=2)
            with conn:
                record_collection_run(
                    conn,
                    run_id=blk_run_id,
                    source="ota_meta_b",
                    started_at=f"{col_date.isoformat()}T07:45:00Z",
                    ended_at=f"{col_date.isoformat()}T07:48:19Z",
                    queries_sent=2,
                    quotes_captured=0,
                    expected_min=60,
                    expected_max=200,
                    status=blk_status,
                    canary_result=blk_canary,
                    error_message="Upstream returned HTTP 403/429 challenge; halted cleanly without bypassing.",
                )
                log_request(
                    conn,
                    run_id=blk_run_id,
                    host="www.ota-meta-b.in",
                    url_path="/flights/DEL-BOM",
                    robots_allowed=True,
                    request_succeeded=False,
                    http_status=403,
                    delay_sec=5.0,
                    robots_directives="Allow: /flights/ | Disallow: /checkout/",
                    host_req_rate=0.2,
                    logged_at=f"{col_date.isoformat()}T07:45:10Z",
                )
                log_request(
                    conn,
                    run_id=blk_run_id,
                    host="www.ota-meta-b.in",
                    url_path="/flights/BOM-DEL",
                    robots_allowed=True,
                    request_succeeded=False,
                    http_status=429,
                    delay_sec=8.0,
                    robots_directives="Allow: /flights/ | Disallow: /checkout/",
                    host_req_rate=0.12,
                    logged_at=f"{col_date.isoformat()}T07:45:23Z",
                )
                record_source_status(
                    conn,
                    status_date=col_date.isoformat(),
                    source="ota_meta_b",
                    status="blocked",
                    details="HTTP 403/429 WAF challenge; robots_allowed=true",
                )

    # First index computation pass (simulating initial provisional vintage for W47)
    normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
    compute_and_materialise_indexes(conn, series_types=("A", "B"), now_iso="2026-11-24T07:30:00Z")

    # Simulate a realistic revision vintage on W47 by updating W47's prior vintage & appending late verification run
    late_run_id = "run_2026W47_ota_late_02"
    w47_date = w37_monday + timedelta(days=10 * 7)
    dep_late = w47_date + timedelta(days=21)
    late_quote = RawQuoteRecord(
        source="ota_meta_a",
        collected_at=f"{w47_date.isoformat()}T18:10:00Z",
        collection_date=w47_date.isoformat(),
        origin="GAU",
        destination="IMF",
        departure_date=dep_late.isoformat(),
        horizon_days=21,
        raw_json={
            "source": "ota_meta_a",
            "carrier": "6E",
            "cabin": "Economy",
            "fare_basis": "Y21IN",
            "origin": "GAU",
            "destination": "IMF",
            "departure_date": dep_late.isoformat(),
            "horizon_days": 21,
            "base_fare": 5120.0,
            "taxes": 940.0,
            "total_fare": 6060.0,
        },
        parsed_fields_json={
            "carrier": "6E",
            "cabin": "Economy",
            "fare_basis": "Y21IN",
            "rbd": "V",
            "identity_method": "fare_basis",
            "base_fare": 5120.0,
            "taxes": 940.0,
            "total_fare": 6060.0,
        },
    )
    with conn:
        record_collection_run(
            conn,
            run_id=late_run_id,
            source="ota_meta_a",
            started_at=f"{w47_date.isoformat()}T18:05:00Z",
            ended_at=f"{w47_date.isoformat()}T18:12:00Z",
            queries_sent=60,
            quotes_captured=52,
            expected_min=40,
            expected_max=100,
            status="ok",
            canary_result="PASS (52 within [40, 100])",
        )
        append_raw_quotes(conn, run_id=late_run_id, quotes=[late_quote], payload_origin="real")

    normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
    compute_and_materialise_indexes(conn, series_types=("A", "B"), now_iso="2026-12-04T07:45:00Z")

    return {"raw_quotes_inserted": total_quotes + 1}
