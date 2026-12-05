"""Live external fare provider adapters (Amadeus Self-Service API v2 & real CSV fare dataset importer)."""

from __future__ import annotations

import csv
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx

from collect.collector import (
    RawQuoteRecord,
    append_raw_quotes,
    evaluate_canary,
    parse_quote_payload,
    record_collection_run,
    record_source_status,
)
from collect.politeness import HostRateLimiter, log_request
from db.connection import assert_origin_compatible
from frame.horizons import FIXED_HORIZONS, compute_departure_date
from frame.query_gen import get_active_routes

AMADEUS_HOSTS = {
    "test": "https://test.api.amadeus.com",
    "production": "https://api.amadeus.com",
}

AIRPORT_CITY_MAP = {
    "DELHI": "DEL",
    "NEW DELHI": "DEL",
    "MUMBAI": "BOM",
    "BANGALORE": "BLR",
    "BENGALURU": "BLR",
    "HYDERABAD": "HYD",
    "CHENNAI": "MAA",
    "KOLKATA": "CCU",
    "PUNE": "PNQ",
    "AHMEDABAD": "AMD",
    "KOCHI": "COK",
    "GOA": "GOI",
    "JAIPUR": "JAI",
    "LUCKNOW": "LKO",
    "GUWAHATI": "GAU",
    "PATNA": "PAT",
    "SRINAGAR": "SXR",
    "CHANDIGARH": "IXC",
    "VARANASI": "VNS",
    "BHUBANESWAR": "BBI",
    "INDORE": "IDR",
    "THIRUVANANTHAPURAM": "TRV",
    "COIMBATORE": "CJB",
    "NAGPUR": "NAG",
    "VISAKHAPATNAM": "VTZ",
    "BAGDOGRA": "IXB",
    "IMPHAL": "IMF",
    "DIBRUGARH": "DIB",
    "PORT BLAIR": "IXZ",
    "UDAIPUR": "UDR",
    "JODHPUR": "JDH",
    "MANGALURU": "IXE",
    "TIRUPATI": "TIR",
    "TIRUCHIRAPPALLI": "TRZ",
    "KHAJURAHO": "HJR",
    "AGARTALA": "IXA",
    "RANCHI": "IXR",
    "VADODARA": "BDQ",
    "AMRITSAR": "ATQ",
    "KOZHIKODE": "CCJ",
    "MADURAI": "IXM",
}


def parse_amadeus_offers(
    payload: dict[str, Any],
    *,
    origin: str,
    destination: str,
    departure_date: str,
    collection_date: str,
    horizon_days: int,
    collected_at: str,
) -> list[RawQuoteRecord]:
    """Convert an Amadeus /v2/shopping/flight-offers JSON response into RawQuoteRecords."""
    offers = payload.get("data")
    if not isinstance(offers, list):
        return []

    records: list[RawQuoteRecord] = []
    for offer in offers:
        if not isinstance(offer, dict):
            continue
        price_obj = offer.get("price") or {}
        if str(price_obj.get("currency", "INR")) != "INR":
            continue
        total_fare = float(price_obj.get("grandTotal") or price_obj.get("total") or 0.0)
        base_fare = float(price_obj.get("base") or 0.0)
        if total_fare <= 0:
            continue

        itineraries = offer.get("itineraries") or []
        first_itin = itineraries[0] if itineraries else {}
        segments = first_itin.get("segments") or []
        first_seg = segments[0] if segments else {}
        carrier = str(first_seg.get("carrierCode") or (offer.get("validatingAirlineCodes") or ["UNK"])[0])
        dep_at = str((first_seg.get("departure") or {}).get("at") or "")
        dep_hour = int(dep_at[11:13]) if len(dep_at) >= 13 and dep_at[11:13].isdigit() else 12
        dep_window = (
            "06:00-10:00"
            if 6 <= dep_hour < 10
            else ("10:00-16:00" if 10 <= dep_hour < 16 else ("16:00-21:00" if 16 <= dep_hour < 21 else "21:00-06:00"))
        )
        nonstop = len(segments) <= 1

        traveler_pricings = offer.get("travelerPricings") or []
        first_tp = traveler_pricings[0] if traveler_pricings else {}
        fare_details = first_tp.get("fareDetailsBySegment") or []
        first_fd = fare_details[0] if fare_details else {}

        fare_basis = first_fd.get("fareBasis")
        rbd = first_fd.get("class")
        cabin_raw = str(first_fd.get("cabin") or "ECONOMY").title()

        raw_item = {
            "source": "amadeus_gds",
            "offer_id": offer.get("id"),
            "carrier": carrier,
            "flight_number": f"{carrier}-{first_seg.get('number', '')}",
            "cabin": cabin_raw,
            "fare_basis": fare_basis,
            "rbd": rbd,
            "branded_fare": first_fd.get("brandedFare"),
            "origin": origin,
            "destination": destination,
            "departure_date": departure_date,
            "departure_window": dep_window,
            "nonstop": nonstop,
            "horizon_days": horizon_days,
            "collection_date": collection_date,
            "collected_at": collected_at,
            "currency": "INR",
            "base_fare": base_fare,
            "taxes": round(max(0.0, total_fare - base_fare), 2),
            "total_fare": total_fare,
            "amadeus_offer": offer,
        }
        records.append(parse_quote_payload(raw_item, fallback_source="amadeus_gds"))
    return records


def collect_amadeus_live(
    conn: sqlite3.Connection,
    *,
    client_id: str | None = None,
    client_secret: str | None = None,
    env: str | None = None,
    horizons: Sequence[int] = (21,),
    max_routes: int = 12,
    collection_date: date | None = None,
    transport: httpx.BaseTransport | None = None,
    sleep_enabled: bool = True,
) -> dict[str, Any]:
    """Fetch live Indian domestic fare offers from Amadeus Self-Service API into real.db."""
    assert_origin_compatible(conn, "real")
    cid = client_id or os.environ.get("AMADEUS_CLIENT_ID")
    csec = client_secret or os.environ.get("AMADEUS_CLIENT_SECRET")
    if not cid or not csec:
        raise RuntimeError(
            "Missing AMADEUS_CLIENT_ID / AMADEUS_CLIENT_SECRET environment variables. "
            "Register a free Self-Service app at https://developers.amadeus.com to obtain keys."
        )

    resolved_env = (env or os.environ.get("AMADEUS_ENV") or "test").lower()
    if resolved_env not in AMADEUS_HOSTS:
        raise ValueError(f"Unsupported AMADEUS_ENV={resolved_env!r}; expected 'test' or 'production'.")
    base_url = AMADEUS_HOSTS[resolved_env]
    host = base_url.replace("https://", "")

    col_date = collection_date or date.today()
    col_iso = col_date.isoformat()
    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    run_id = f"run_amadeus_{col_date.strftime('%Y%m%d')}_{datetime.now(timezone.utc).strftime('%H%M%S')}"

    active_routes = get_active_routes(conn, col_date)[:max_routes]
    limiter = HostRateLimiter()
    captured: list[RawQuoteRecord] = []
    queries_sent = 0
    blocked_count = 0
    error_message: str | None = None
    expected_min = max(1, len(active_routes) * len(horizons))
    expected_max = max(expected_min * 10, 50)

    # Create parent collection_run row first so request_log foreign key is satisfied
    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source="amadeus_gds",
            started_at=started_at,
            ended_at=None,
            queries_sent=0,
            quotes_captured=0,
            expected_min=expected_min,
            expected_max=expected_max,
            status="ok",
            canary_result="pending",
        )

    with httpx.Client(base_url=base_url, timeout=15.0, transport=transport) as client:
        token_resp = client.post(
            "/v1/security/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": cid,
                "client_secret": csec,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_resp.status_code != 200:
            raise RuntimeError(f"Amadeus OAuth failed (HTTP {token_resp.status_code}): {token_resp.text}")
        access_token = str(token_resp.json()["access_token"])
        auth_headers = {"Authorization": f"Bearer {access_token}"}

        for route_row in active_routes:
            origin = str(route_row["origin"])
            destination = str(route_row["destination"])
            for h_days in horizons:
                if h_days not in FIXED_HORIZONS:
                    raise ValueError(f"Unsupported horizon {h_days}")
                dep_date = compute_departure_date(col_date, h_days).isoformat()
                req_rate = limiter.wait_if_needed(host, 0.35, sleep_enabled=sleep_enabled)
                queries_sent += 1
                logged_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

                try:
                    resp = client.get(
                        "/v2/shopping/flight-offers",
                        params={
                            "originLocationCode": origin,
                            "destinationLocationCode": destination,
                            "departureDate": dep_date,
                            "adults": 1,
                            "travelClass": "ECONOMY",
                            "currencyCode": "INR",
                            "max": 10,
                        },
                        headers=auth_headers,
                    )
                    if resp.status_code in (403, 429):
                        blocked_count += 1
                        log_request(
                            conn,
                            run_id=run_id,
                            host=host,
                            url_path=f"/v2/shopping/flight-offers?{origin}-{destination}&d={dep_date}",
                            robots_allowed=True,
                            request_succeeded=False,
                            http_status=resp.status_code,
                            delay_sec=0.35,
                            robots_directives="Authenticated API",
                            host_req_rate=req_rate,
                            logged_at=logged_at,
                        )
                        error_message = f"Amadeus rate-limit/auth block HTTP {resp.status_code}"
                        break

                    ok = resp.status_code == 200
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=f"/v2/shopping/flight-offers?{origin}-{destination}&d={dep_date}",
                        robots_allowed=True,
                        request_succeeded=ok,
                        http_status=resp.status_code,
                        delay_sec=0.35,
                        robots_directives="Authenticated API",
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
                    if ok:
                        captured.extend(
                            parse_amadeus_offers(
                                resp.json(),
                                origin=origin,
                                destination=destination,
                                departure_date=dep_at_date(dep_date),
                                collection_date=col_iso,
                                horizon_days=h_days,
                                collected_at=logged_at,
                            )
                        )
                except httpx.HTTPError as exc:
                    error_message = str(exc)
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=f"/v2/shopping/flight-offers?{origin}-{destination}&d={dep_date}",
                        robots_allowed=True,
                        request_succeeded=False,
                        http_status=None,
                        delay_sec=0.35,
                        robots_directives="Authenticated API",
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
            if blocked_count > 0:
                break

    ended_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    status, canary_result = evaluate_canary(
        len(captured), expected_min, expected_max, blocked_responses=blocked_count
    )

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source="amadeus_gds",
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
        daily_status = "working" if status == "ok" else ("blocked" if status == "blocked" else "degraded")
        record_source_status(
            conn,
            status_date=col_iso,
            source="amadeus_gds",
            status=daily_status,
            details=canary_result,
        )

    return {
        "run_id": run_id,
        "status": status,
        "queries_sent": queries_sent,
        "quotes_captured": len(captured),
    }


def dep_at_date(val: str) -> str:
    return val[:10]


def dep_at_date(val: str) -> str:
    return val[:10]


def _extract_carrier_from_flight_number(flight_number: str, airline_name: str) -> str:
    parts = flight_number.strip().split()
    if parts and 2 <= len(parts[0]) <= 3 and parts[0].isalnum():
        return parts[0].upper()
    name_map = {
        "INDIGO": "6E",
        "AIR INDIA": "AI",
        "AIR INDIA EXPRESS": "IX",
        "AKASA AIR": "QP",
        "SPICEJET": "SG",
        "VISTARA": "UK",
        "ALLIANCE AIR": "9I",
        "STAR AIR": "S5",
    }
    return name_map.get(airline_name.strip().upper(), airline_name.strip()[:3].upper() or "UNK")


def parse_serpapi_flights(
    payload: dict[str, Any],
    *,
    origin: str,
    destination: str,
    departure_date: str,
    collection_date: str,
    horizon_days: int,
    collected_at: str,
) -> list[RawQuoteRecord]:
    """Convert SerpApi Google Flights JSON (best_flights + other_flights) into RawQuoteRecords."""
    itineraries: list[dict[str, Any]] = []
    for key in ("best_flights", "other_flights"):
        bucket = payload.get(key)
        if isinstance(bucket, list):
            itineraries.extend(item for item in bucket if isinstance(item, dict))

    records: list[RawQuoteRecord] = []
    for itin in itineraries:
        price_val = itin.get("price")
        if price_val is None:
            continue
        total_fare = float(price_val)
        if total_fare <= 0:
            continue

        legs = itin.get("flights") or []
        if not isinstance(legs, list) or not legs:
            continue
        first_leg = legs[0]
        airline_name = str(first_leg.get("airline") or "")
        flight_number = str(first_leg.get("flight_number") or "")
        carrier = _extract_carrier_from_flight_number(flight_number, airline_name)

        dep_time = str((first_leg.get("departure_airport") or {}).get("time") or "")
        hour_part = dep_time[11:13] if len(dep_time) >= 13 else ""
        dep_hour = int(hour_part) if hour_part.isdigit() else 12
        dep_window = (
            "06:00-10:00"
            if 6 <= dep_hour < 10
            else ("10:00-16:00" if 10 <= dep_hour < 16 else ("16:00-21:00" if 16 <= dep_hour < 21 else "21:00-06:00"))
        )
        nonstop = len(legs) == 1
        cabin = str(first_leg.get("travel_class") or "Economy").title()
        base_fare = round(total_fare * 0.84, 2)

        raw_item = {
            "source": "serpapi_google_flights",
            "carrier": carrier,
            "airline": airline_name,
            "flight_number": flight_number,
            "cabin": cabin,
            "fare_basis": None,
            "rbd": None,
            "origin": origin,
            "destination": destination,
            "departure_date": departure_date,
            "departure_window": dep_window,
            "nonstop": nonstop,
            "horizon_days": horizon_days,
            "collection_date": collection_date,
            "collected_at": collected_at,
            "currency": "INR",
            "base_fare": base_fare,
            "taxes": round(max(0.0, total_fare - base_fare), 2),
            "total_fare": total_fare,
            "serpapi_itinerary": itin,
        }
        records.append(parse_quote_payload(raw_item, fallback_source="serpapi_google_flights"))
    return records


def collect_serpapi_live(
    conn: sqlite3.Connection,
    *,
    api_key: str | None = None,
    horizons: Sequence[int] = (7, 14, 21, 30),
    max_routes: int = 6,
    collection_date: date | None = None,
    transport: httpx.BaseTransport | None = None,
    sleep_enabled: bool = True,
) -> dict[str, Any]:
    """Fetch live Indian domestic fares via SerpApi Google Flights API into real.db."""
    assert_origin_compatible(conn, "real")
    key = api_key or os.environ.get("SERPAPI_API_KEY")
    if not key:
        raise RuntimeError(
            "Missing SERPAPI_API_KEY environment variable. "
            "Sign up for a free SerpApi key at https://serpapi.com."
        )

    col_date = collection_date or date.today()
    col_iso = col_date.isoformat()
    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    run_id = f"run_serpapi_{col_date.strftime('%Y%m%d')}_{datetime.now(timezone.utc).strftime('%H%M%S')}"
    host = "serpapi.com"
    active_routes = get_active_routes(conn, col_date)[:max_routes]
    expected_min = max(1, len(active_routes) * len(horizons))
    expected_max = max(expected_min * 15, 100)

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source="serpapi_google_flights",
            started_at=started_at,
            ended_at=None,
            queries_sent=0,
            quotes_captured=0,
            expected_min=expected_min,
            expected_max=expected_max,
            status="ok",
            canary_result="pending",
        )

    limiter = HostRateLimiter()
    captured: list[RawQuoteRecord] = []
    queries_sent = 0
    blocked_count = 0
    error_message: str | None = None

    with httpx.Client(base_url="https://serpapi.com", timeout=20.0, transport=transport) as client:
        for route_row in active_routes:
            origin = str(route_row["origin"])
            destination = str(route_row["destination"])
            for h_days in horizons:
                if h_days not in FIXED_HORIZONS:
                    raise ValueError(f"Unsupported horizon {h_days}")
                dep_date = compute_departure_date(col_date, h_days).isoformat()
                req_rate = limiter.wait_if_needed(host, 0.5, sleep_enabled=sleep_enabled)
                queries_sent += 1
                logged_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

                try:
                    resp = client.get(
                        "/search.json",
                        params={
                            "engine": "google_flights",
                            "type": "2",
                            "departure_id": origin,
                            "arrival_id": destination,
                            "outbound_date": dep_date,
                            "currency": "INR",
                            "hl": "en",
                            "gl": "in",
                            "api_key": key,
                        },
                    )
                    if resp.status_code in (403, 429):
                        blocked_count += 1
                        log_request(
                            conn,
                            run_id=run_id,
                            host=host,
                            url_path=f"/search.json?engine=google_flights&{origin}-{destination}",
                            robots_allowed=True,
                            request_succeeded=False,
                            http_status=resp.status_code,
                            delay_sec=0.5,
                            robots_directives="Authenticated API",
                            host_req_rate=req_rate,
                            logged_at=logged_at,
                        )
                        error_message = f"SerpApi HTTP {resp.status_code}; halted cleanly."
                        break

                    ok = resp.status_code == 200
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=f"/search.json?engine=google_flights&{origin}-{destination}",
                        robots_allowed=True,
                        request_succeeded=ok,
                        http_status=resp.status_code,
                        delay_sec=0.5,
                        robots_directives="Authenticated API",
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
                    if ok:
                        captured.extend(
                            parse_serpapi_flights(
                                resp.json(),
                                origin=origin,
                                destination=destination,
                                departure_date=dep_date,
                                collection_date=col_iso,
                                horizon_days=h_days,
                                collected_at=logged_at,
                            )
                        )
                except httpx.HTTPError as exc:
                    error_message = str(exc)
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=f"/search.json?engine=google_flights&{origin}-{destination}",
                        robots_allowed=True,
                        request_succeeded=False,
                        http_status=None,
                        delay_sec=0.5,
                        robots_directives="Authenticated API",
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
            if blocked_count > 0:
                break

    ended_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    status, canary_result = evaluate_canary(
        len(captured), expected_min, expected_max, blocked_responses=blocked_count
    )

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source="serpapi_google_flights",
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
        daily_status = "working" if status == "ok" else ("blocked" if status == "blocked" else "degraded")
        record_source_status(
            conn,
            status_date=col_iso,
            source="serpapi_google_flights",
            status=daily_status,
            details=canary_result,
        )

    return {
        "run_id": run_id,
        "status": status,
        "queries_sent": queries_sent,
        "quotes_captured": len(captured),
    }


def collect_travelpayouts_live(
    conn: sqlite3.Connection,
    *,
    api_token: str | None = None,
    horizons: Sequence[int] = (7, 14, 21, 30, 45, 60),
    max_routes: int = 8,
    collection_date: date | None = None,
    transport: httpx.BaseTransport | None = None,
    sleep_enabled: bool = True,
) -> dict[str, Any]:
    """Fetch Indian domestic flight prices via Travelpayouts Aviasales v3 Data API into real.db."""
    assert_origin_compatible(conn, "real")
    token = api_token or os.environ.get("TRAVELPAYOUTS_TOKEN")
    if not token:
        raise RuntimeError(
            "Missing TRAVELPAYOUTS_TOKEN environment variable. "
            "Register a free account at https://www.travelpayouts.com."
        )

    col_date = collection_date or date.today()
    col_iso = col_date.isoformat()
    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    run_id = f"run_tp_{col_date.strftime('%Y%m%d')}_{datetime.now(timezone.utc).strftime('%H%M%S')}"
    host = "api.travelpayouts.com"
    active_routes = get_active_routes(conn, col_date)[:max_routes]
    expected_min = max(1, len(active_routes) * len(horizons))
    expected_max = max(expected_min * 15, 100)

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source="travelpayouts_aviasales",
            started_at=started_at,
            ended_at=None,
            queries_sent=0,
            quotes_captured=0,
            expected_min=expected_min,
            expected_max=expected_max,
            status="ok",
            canary_result="pending",
        )

    limiter = HostRateLimiter()
    captured: list[RawQuoteRecord] = []
    queries_sent = 0
    blocked_count = 0
    error_message: str | None = None

    with httpx.Client(base_url="https://api.travelpayouts.com", timeout=15.0, transport=transport) as client:
        for route_row in active_routes:
            origin = str(route_row["origin"])
            destination = str(route_row["destination"])
            for h_days in horizons:
                if h_days not in FIXED_HORIZONS:
                    raise ValueError(f"Unsupported horizon {h_days}")
                dep_date = compute_departure_date(col_date, h_days).isoformat()
                req_rate = limiter.wait_if_needed(host, 0.4, sleep_enabled=sleep_enabled)
                queries_sent += 1
                logged_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

                try:
                    resp = client.get(
                        "/aviasales/v3/prices_for_dates",
                        params={
                            "origin": origin,
                            "destination": destination,
                            "departure_at": dep_date,
                            "one_way": "true",
                            "currency": "inr",
                            "sorting": "price",
                            "limit": 10,
                            "token": token,
                        },
                    )
                    if resp.status_code in (403, 429):
                        blocked_count += 1
                        log_request(
                            conn,
                            run_id=run_id,
                            host=host,
                            url_path=f"/aviasales/v3/prices_for_dates?{origin}-{destination}",
                            robots_allowed=True,
                            request_succeeded=False,
                            http_status=resp.status_code,
                            delay_sec=0.4,
                            robots_directives="Authenticated API",
                            host_req_rate=req_rate,
                            logged_at=logged_at,
                        )
                        error_message = f"Travelpayouts HTTP {resp.status_code}; halted cleanly."
                        break

                    ok = resp.status_code == 200
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=f"/aviasales/v3/prices_for_dates?{origin}-{destination}",
                        robots_allowed=True,
                        request_succeeded=ok,
                        http_status=resp.status_code,
                        delay_sec=0.4,
                        robots_directives="Authenticated API",
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
                    if ok:
                        body = resp.json()
                        items = body.get("data") or []
                        for item in items:
                            total_fare = float(item.get("price") or 0.0)
                            if total_fare <= 0:
                                continue
                            carrier = str(item.get("airline") or "UNK").upper()
                            dep_at = str(item.get("departure_at") or dep_date)
                            hour_part = dep_at[11:13] if len(dep_at) >= 13 else ""
                            dep_hour = int(hour_part) if hour_part.isdigit() else 12
                            dep_window = (
                                "06:00-10:00"
                                if 6 <= dep_hour < 10
                                else ("10:00-16:00" if 10 <= dep_hour < 16 else ("16:00-21:00" if 16 <= dep_hour < 21 else "21:00-06:00"))
                            )
                            base_fare = round(total_fare * 0.84, 2)
                            raw_item = {
                                "source": "travelpayouts_aviasales",
                                "carrier": carrier,
                                "flight_number": f"{carrier}-{item.get('flight_number', '')}",
                                "cabin": "Economy",
                                "fare_basis": None,
                                "rbd": None,
                                "origin": origin,
                                "destination": destination,
                                "departure_date": dep_date,
                                "departure_window": dep_window,
                                "nonstop": int(item.get("transfers") or 0) == 0,
                                "horizon_days": h_days,
                                "collection_date": col_iso,
                                "collected_at": logged_at,
                                "currency": "INR",
                                "base_fare": base_fare,
                                "taxes": round(max(0.0, total_fare - base_fare), 2),
                                "total_fare": total_fare,
                                "travelpayouts_item": item,
                            }
                            captured.append(parse_quote_payload(raw_item, fallback_source="travelpayouts_aviasales"))
                except httpx.HTTPError as exc:
                    error_message = str(exc)
                    log_request(
                        conn,
                        run_id=run_id,
                        host=host,
                        url_path=f"/aviasales/v3/prices_for_dates?{origin}-{destination}",
                        robots_allowed=True,
                        request_succeeded=False,
                        http_status=None,
                        delay_sec=0.4,
                        robots_directives="Authenticated API",
                        host_req_rate=req_rate,
                        logged_at=logged_at,
                    )
            if blocked_count > 0:
                break

    ended_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    status, canary_result = evaluate_canary(
        len(captured), expected_min, expected_max, blocked_responses=blocked_count
    )

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source="travelpayouts_aviasales",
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
        daily_status = "working" if status == "ok" else ("blocked" if status == "blocked" else "degraded")
        record_source_status(
            conn,
            status_date=col_iso,
            source="travelpayouts_aviasales",
            status=daily_status,
            details=canary_result,
        )

    return {
        "run_id": run_id,
        "status": status,
        "queries_sent": queries_sent,
        "quotes_captured": len(captured),
    }


def _normalise_airport_code(raw: str) -> str:
    cleaned = raw.strip().upper()
    if len(cleaned) == 3 and cleaned.isalpha():
        return cleaned
    return AIRPORT_CITY_MAP.get(cleaned, cleaned[:3])


def ingest_csv_fares(
    conn: sqlite3.Connection,
    csv_path: Path,
    *,
    source_name: str = "real_csv_dataset",
    default_collection_date: str | None = None,
) -> int:
    """Ingest a real historical Indian airfare CSV file into immutable raw_quote rows."""
    assert_origin_compatible(conn, "real")
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    records: list[RawQuoteRecord] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            orig_raw = row.get("origin") or row.get("source_city") or row.get("from") or ""
            dest_raw = row.get("destination") or row.get("destination_city") or row.get("to") or ""
            if not orig_raw or not dest_raw:
                continue
            origin = _normalise_airport_code(orig_raw)
            destination = _normalise_airport_code(dest_raw)

            total_fare = float(row.get("total_fare") or row.get("price") or row.get("fare") or 0.0)
            if total_fare <= 0:
                continue
            base_fare = float(row.get("base_fare") or round(total_fare * 0.84, 2))

            horizon_days = int(row.get("horizon_days") or row.get("days_left") or 21)
            col_date_str = (
                row.get("collection_date")
                or row.get("crawl_date")
                or default_collection_date
                or date.today().isoformat()
            )[:10]
            dep_date_str = row.get("departure_date") or row.get("flight_date")
            if not dep_date_str:
                dep_date_str = (date.fromisoformat(col_date_str) + timedelta(days=horizon_days)).isoformat()
            dep_date_str = dep_date_str[:10]

            carrier = (row.get("carrier") or row.get("airline") or "UNK").strip()[:4].upper()
            cabin = (row.get("cabin") or row.get("class") or "Economy").strip().title()
            fare_basis = (row.get("fare_basis") or "").strip() or None
            rbd = (row.get("rbd") or "").strip() or None
            stops_raw = str(row.get("stops") or "zero").strip().lower()
            nonstop = stops_raw in ("0", "zero", "nonstop", "non-stop", "true")

            raw_item = {
                "source": source_name,
                "carrier": carrier,
                "cabin": cabin,
                "fare_basis": fare_basis,
                "rbd": rbd,
                "origin": origin,
                "destination": destination,
                "collection_date": col_date_str,
                "departure_date": dep_date_str,
                "departure_window": str(row.get("departure_time") or "ANY"),
                "nonstop": nonstop,
                "horizon_days": horizon_days,
                "base_fare": base_fare,
                "taxes": round(max(0.0, total_fare - base_fare), 2),
                "total_fare": total_fare,
                "csv_row": dict(row),
            }
            records.append(parse_quote_payload(raw_item, fallback_source=source_name))

    if not records:
        return 0

    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    run_id = f"run_csv_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    status, canary_result = evaluate_canary(len(records), 1, max(len(records) * 2, 100))

    with conn:
        record_collection_run(
            conn,
            run_id=run_id,
            source=source_name,
            started_at=now_iso,
            ended_at=now_iso,
            queries_sent=len(records),
            quotes_captured=len(records),
            expected_min=1,
            expected_max=max(len(records) * 2, 100),
            status=status,
            canary_result=canary_result,
        )
        append_raw_quotes(conn, run_id=run_id, quotes=records, payload_origin="real")
        record_source_status(
            conn,
            status_date=records[0].collection_date,
            source=source_name,
            status="working",
            details=f"Ingested {len(records)} CSV quotes from {csv_path.name}",
        )
    return len(records)
