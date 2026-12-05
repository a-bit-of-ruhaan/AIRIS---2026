"""Tests for live Amadeus GDS adapter and real CSV fare dataset importer."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from cli import main as cli_main
from collect.live_providers import (
    collect_amadeus_live,
    collect_serpapi_live,
    collect_travelpayouts_live,
    ingest_csv_fares,
)
from db.connection import get_ro_connection, get_rw_connection


def test_amadeus_adapter_parses_fare_basis_and_rbd(tmp_path: Path) -> None:
    db_path = tmp_path / "real.db"
    assert cli_main(["init-db", "--origin", "real", "--db", str(db_path)]) == 0

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/security/oauth2/token":
            return httpx.Response(200, json={"access_token": "tok_test_123"})
        if request.url.path == "/v2/shopping/flight-offers":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "1",
                            "price": {"currency": "INR", "total": "5430.00", "base": "4800.00"},
                            "validatingAirlineCodes": ["AI"],
                            "itineraries": [
                                {
                                    "segments": [
                                        {
                                            "carrierCode": "AI",
                                            "number": "887",
                                            "departure": {"iataCode": "DEL", "at": "2026-12-25T06:00:00"},
                                            "arrival": {"iataCode": "BOM", "at": "2026-12-25T08:10:00"},
                                        }
                                    ]
                                }
                            ],
                            "travelerPricings": [
                                {
                                    "fareDetailsBySegment": [
                                        {
                                            "cabin": "ECONOMY",
                                            "class": "S",
                                            "fareBasis": "SXIPIN",
                                            "brandedFare": "SAVER",
                                        }
                                    ]
                                }
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    conn = get_rw_connection(db_path, expected_origin="real")
    try:
        res = collect_amadeus_live(
            conn,
            client_id="cid",
            client_secret="csec",
            max_routes=2,
            horizons=(21,),
            collection_date=date(2026, 12, 4),
            transport=transport,
            sleep_enabled=False,
        )
        assert res["status"] == "ok"
        assert res["quotes_captured"] == 2
    finally:
        conn.close()

    ro = get_ro_connection(db_path, expected_origin="real")
    try:
        rows = ro.execute("SELECT parsed_fields_json FROM raw_quote").fetchall()
        assert len(rows) == 2
        parsed = json.loads(str(rows[0]["parsed_fields_json"]))
        assert parsed["fare_basis"] == "SXIPIN"
        assert parsed["rbd"] == "S"
        assert parsed["identity_method"] == "fare_basis"
        assert parsed["total_fare"] == 5430.0
    finally:
        ro.close()


def test_csv_fare_importer_end_to_end(tmp_path: Path) -> None:
    db_path = tmp_path / "real.db"
    csv_path = tmp_path / "indian_fares.csv"
    csv_path.write_text(
        "\n".join(
            [
                "airline,source_city,destination_city,stops,class,days_left,price,collection_date",
                "IndiGo,Delhi,Mumbai,zero,Economy,21,5120,2026-11-27",
                "Air India,Delhi,Mumbai,zero,Economy,21,5480,2026-11-27",
                "IndiGo,Delhi,Mumbai,zero,Economy,21,5290,2026-12-04",
                "Air India,Delhi,Mumbai,zero,Economy,21,5610,2026-12-04",
            ]
        ),
        encoding="utf-8",
    )
    assert cli_main(["init-db", "--origin", "real", "--db", str(db_path)]) == 0
    conn = get_rw_connection(db_path, expected_origin="real")
    try:
        count = ingest_csv_fares(conn, csv_path)
        assert count == 4
    finally:
        conn.close()

    assert cli_main(["ingest-csv", "--file", str(csv_path), "--db", str(db_path), "--overwrite"]) == 0
    ro = get_ro_connection(db_path, expected_origin="real")
    try:
        idx_count = ro.execute("SELECT COUNT(*) FROM index_value WHERE estimator = 'geks_jevons'").fetchone()[0]
        assert idx_count >= 2
    finally:
        ro.close()


def test_serpapi_google_flights_adapter(tmp_path: Path) -> None:
    db_path = tmp_path / "real.db"
    assert cli_main(["init-db", "--origin", "real", "--db", str(db_path)]) == 0

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search.json":
            return httpx.Response(
                200,
                json={
                    "best_flights": [
                        {
                            "price": 5190,
                            "flights": [
                                {
                                    "airline": "IndiGo",
                                    "flight_number": "6E 2134",
                                    "travel_class": "Economy",
                                    "departure_airport": {"id": "DEL", "time": "2026-12-25 08:30"},
                                    "arrival_airport": {"id": "BOM", "time": "2026-12-25 10:45"},
                                }
                            ],
                        }
                    ],
                    "other_flights": [
                        {
                            "price": 5840,
                            "flights": [
                                {
                                    "airline": "Air India",
                                    "flight_number": "AI 865",
                                    "travel_class": "Economy",
                                    "departure_airport": {"id": "DEL", "time": "2026-12-25 14:15"},
                                    "arrival_airport": {"id": "BOM", "time": "2026-12-25 16:30"},
                                }
                            ],
                        }
                    ],
                },
            )
        return httpx.Response(404)

    conn = get_rw_connection(db_path, expected_origin="real")
    try:
        res = collect_serpapi_live(
            conn,
            api_key="serp_test_key",
            max_routes=2,
            horizons=(21,),
            collection_date=date(2026, 12, 4),
            transport=httpx.MockTransport(handler),
            sleep_enabled=False,
        )
        assert res["status"] == "ok"
        assert res["quotes_captured"] == 4
    finally:
        conn.close()

    ro = get_ro_connection(db_path, expected_origin="real")
    try:
        rows = ro.execute("SELECT parsed_fields_json FROM raw_quote").fetchall()
        carriers = {json.loads(str(r["parsed_fields_json"]))["carrier"] for r in rows}
        assert carriers == {"6E", "AI"}
    finally:
        ro.close()


def test_serpapi_default_multi_horizon_builds_multi_period_series_b(tmp_path: Path) -> None:
    from index.pipeline import compute_and_materialise_indexes
    from normalise.parser import normalise_raw_quotes

    db_path = tmp_path / "real.db"
    assert cli_main(["init-db", "--origin", "real", "--db", str(db_path)]) == 0

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search.json":
            return httpx.Response(
                200,
                json={
                    "best_flights": [
                        {
                            "price": 5200,
                            "flights": [
                                {
                                    "airline": "IndiGo",
                                    "flight_number": "6E 2134",
                                    "travel_class": "Economy",
                                    "departure_airport": {"id": "DEL", "time": "2026-12-25 08:30"},
                                }
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    conn = get_rw_connection(db_path, expected_origin="real")
    try:
        res = collect_serpapi_live(
            conn,
            api_key="serp_test_key",
            max_routes=2,
            collection_date=date(2026, 12, 5),
            transport=httpx.MockTransport(handler),
            sleep_enabled=False,
        )
        assert res["status"] == "ok"
        assert res["quotes_captured"] == 8  # 2 routes * 4 horizons (7, 14, 21, 30)
        normalise_raw_quotes(conn, series_type="A", price_concept="all_inclusive")
        compute_and_materialise_indexes(conn, series_types=("A", "B"))
    finally:
        conn.close()

    ro = get_ro_connection(db_path, expected_origin="real")
    try:
        b_periods = ro.execute(
            "SELECT DISTINCT period_id FROM index_value WHERE series_type = 'B' AND estimator = 'geks_jevons' ORDER BY period_id"
        ).fetchall()
        assert len(b_periods) == 4
    finally:
        ro.close()


def test_travelpayouts_adapter(tmp_path: Path) -> None:
    db_path = tmp_path / "real.db"
    assert cli_main(["init-db", "--origin", "real", "--db", str(db_path)]) == 0

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/aviasales/v3/prices_for_dates":
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": [
                        {
                            "airline": "QP",
                            "flight_number": "1352",
                            "price": 4890,
                            "transfers": 0,
                            "departure_at": "2026-12-25T07:20:00+05:30",
                        }
                    ],
                },
            )
        return httpx.Response(404)

    conn = get_rw_connection(db_path, expected_origin="real")
    try:
        res = collect_travelpayouts_live(
            conn,
            api_token="tp_test_token",
            max_routes=2,
            horizons=(21,),
            collection_date=date(2026, 12, 4),
            transport=httpx.MockTransport(handler),
            sleep_enabled=False,
        )
        assert res["status"] == "ok"
        assert res["quotes_captured"] == 2
    finally:
        conn.close()
