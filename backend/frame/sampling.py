"""Stratified systematic PPS sampling and Horvitz-Thompson weight calculation."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Sequence

from db.connection import DatabaseConnection

Stratum = Literal["metro_trunk", "metro_tier2", "thin_regional"]
WeightProvenance = Literal["DGCA", "illustrative"]

VALID_STRATA: tuple[Stratum, ...] = ("metro_trunk", "metro_tier2", "thin_regional")
DEFAULT_ROUTES_SEED_PATH = Path(__file__).resolve().parent / "routes_seed.json"


@dataclass(frozen=True, slots=True)
class SeedRoute:
    """Candidate route from the sampling frame seed file."""

    route_id: str
    origin: str
    destination: str
    stratum: Stratum
    size_measure: float
    weight_provenance: WeightProvenance


@dataclass(frozen=True, slots=True)
class SampledRoute:
    """Selected route with inclusion probability and normalised Horvitz-Thompson weight."""

    route_id: str
    origin: str
    destination: str
    stratum: Stratum
    size_measure: float
    inclusion_prob: float
    ht_weight: float
    weight_provenance: WeightProvenance


def load_routes_seed(seed_path: Path | str | None = None) -> list[SeedRoute]:
    """Load and validate candidate routes from routes_seed.json."""
    path = Path(seed_path) if seed_path is not None else DEFAULT_ROUTES_SEED_PATH
    raw_items = json.loads(path.read_text(encoding="utf-8"))
    routes: list[SeedRoute] = []
    seen_ids: set[str] = set()
    for item in raw_items:
        route_id = str(item["route_id"])
        if route_id in seen_ids:
            raise ValueError(f"Duplicate route_id in seed file: {route_id}")
        seen_ids.add(route_id)
        stratum = item["stratum"]
        if stratum not in VALID_STRATA:
            raise ValueError(f"Invalid stratum {stratum!r} for route {route_id}")
        size_measure = float(item["size_measure"])
        if size_measure <= 0:
            raise ValueError(f"size_measure must be positive for route {route_id}")
        provenance = item["weight_provenance"]
        if provenance not in ("DGCA", "illustrative"):
            raise ValueError(f"Invalid weight_provenance {provenance!r} for route {route_id}")
        routes.append(
            SeedRoute(
                route_id=route_id,
                origin=str(item["origin"]),
                destination=str(item["destination"]),
                stratum=stratum,
                size_measure=size_measure,
                weight_provenance=provenance,
            )
        )
    return routes


def _pps_sample_stratum(
    stratum_routes: Sequence[SeedRoute],
    target_n: int,
    rng: random.Random,
) -> list[tuple[SeedRoute, float]]:
    """Select routes in one stratum via certainty extraction + systematic PPS."""
    if target_n <= 0 or not stratum_routes:
        return []
    if target_n >= len(stratum_routes):
        return [(r, 1.0) for r in stratum_routes]

    pool = list(stratum_routes)
    selected: list[tuple[SeedRoute, float]] = []
    remaining_n = target_n

    # Iterative certainty extraction: any unit with pi_r >= 1.0 is taken with prob 1.
    while remaining_n > 0 and pool:
        total_size = sum(r.size_measure for r in pool)
        if total_size <= 0:
            raise ValueError("Stratum total size_measure must be positive.")
        certainties = [r for r in pool if (remaining_n * r.size_measure / total_size) >= 1.0]
        if not certainties:
            break
        certainty_ids = {r.route_id for r in certainties}
        for r in certainties:
            selected.append((r, 1.0))
        pool = [r for r in pool if r.route_id not in certainty_ids]
        remaining_n -= len(certainties)

    if remaining_n <= 0 or not pool:
        return selected

    # Deterministic random order before systematic PPS sweep.
    rng.shuffle(pool)
    total_size = sum(r.size_measure for r in pool)
    probs = [remaining_n * r.size_measure / total_size for r in pool]

    start = rng.random()  # Uniform in [0, 1)
    cum = 0.0
    k = 0
    for r, pi_r in zip(pool, probs):
        next_cum = cum + pi_r
        threshold = start + k
        if cum <= threshold < next_cum or (k < remaining_n and next_cum >= remaining_n - 1e-12 and threshold >= cum):
            # Guard floating-point boundary at the end of the cumulative interval
            if threshold < next_cum + 1e-12:
                selected.append((r, pi_r))
                k += 1
        cum = next_cum

    return selected


def sample_stratified_pps(
    routes: Sequence[SeedRoute],
    stratum_sample_sizes: dict[Stratum, int] | None = None,
    seed: int = 20260101,
) -> list[SampledRoute]:
    """Draw a stratified systematic PPS sample and compute normalised HT weights.

    If stratum_sample_sizes is None, all routes in each stratum are included with
    inclusion_prob = 1.0 (census of the seed frame).
    Horvitz-Thompson weights follow w_r = size_r / pi_r, normalised so sum(w_r) = 1.
    """
    by_stratum: dict[Stratum, list[SeedRoute]] = defaultdict(list)
    for r in routes:
        by_stratum[r.stratum].append(r)

    rng = random.Random(seed)
    selected_with_pi: list[tuple[SeedRoute, float]] = []

    for stratum in VALID_STRATA:
        group = sorted(by_stratum.get(stratum, []), key=lambda x: x.route_id)
        if not group:
            continue
        target_n = len(group) if stratum_sample_sizes is None else stratum_sample_sizes.get(stratum, 0)
        selected_with_pi.extend(_pps_sample_stratum(group, target_n, rng))

    if not selected_with_pi:
        raise ValueError("PPS sampling selected zero routes.")

    raw_ht = [r.size_measure / pi_r for r, pi_r in selected_with_pi]
    total_ht = sum(raw_ht)
    if total_ht <= 0:
        raise ValueError("Sum of Horvitz-Thompson weights must be positive.")

    sampled = [
        SampledRoute(
            route_id=r.route_id,
            origin=r.origin,
            destination=r.destination,
            stratum=r.stratum,
            size_measure=r.size_measure,
            inclusion_prob=pi_r,
            ht_weight=ht / total_ht,
            weight_provenance=r.weight_provenance,
        )
        for (r, pi_r), ht in zip(selected_with_pi, raw_ht)
    ]
    return sampled


def populate_sampling_frame(
    conn: DatabaseConnection,
    sampled_routes: Sequence[SampledRoute],
    valid_from: str = "2026-01-01",
) -> int:
    """Persist sampled routes and active frame_membership entries into the database."""
    with conn:
        conn.executemany(
            """
            INSERT INTO route (
                route_id, origin, destination, stratum,
                size_measure, inclusion_prob, ht_weight, weight_provenance
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(route_id) DO UPDATE SET
                origin = excluded.origin,
                destination = excluded.destination,
                stratum = excluded.stratum,
                size_measure = excluded.size_measure,
                inclusion_prob = excluded.inclusion_prob,
                ht_weight = excluded.ht_weight,
                weight_provenance = excluded.weight_provenance
            """,
            [
                (
                    r.route_id,
                    r.origin,
                    r.destination,
                    r.stratum,
                    r.size_measure,
                    r.inclusion_prob,
                    r.ht_weight,
                    r.weight_provenance,
                )
                for r in sampled_routes
            ],
        )
        existing_routes = {
            str(row["route_id"])
            for row in conn.execute(
                "SELECT route_id FROM frame_membership WHERE valid_from = ? AND valid_to IS NULL",
                (valid_from,),
            ).fetchall()
        }
        missing_fm = [
            (r.route_id, valid_from)
            for r in sampled_routes
            if r.route_id not in existing_routes
        ]
        if missing_fm:
            conn.executemany(
                "INSERT INTO frame_membership (route_id, valid_from, valid_to) VALUES (?, ?, NULL)",
                missing_fm,
            )
    return len(sampled_routes)
