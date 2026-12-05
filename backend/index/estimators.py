"""Pure statistical index estimators: GEKS-Jevons, TPD WLS, Naive Mean, Bootstrap CI & Grading."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Sequence

import numpy as np

CoverageGrade = Literal["A", "B", "C", "D"]
SpliceMethod = Literal["mean_splice", "movement_splice", "window_splice"]

GRADE_ORDER: dict[CoverageGrade, int] = {"A": 0, "B": 1, "C": 2, "D": 3}


@dataclass(frozen=True, slots=True)
class CellObs:
    """Elementary cell observation for a single period."""

    cell_id: int
    route_id: str
    stratum: str
    carrier: str
    horizon_days: int
    identity_method: str
    geom_mean: float
    obs_count: int
    ht_weight: float


@dataclass(frozen=True, slots=True)
class GradeResult:
    """Worst-of coverage grading result across all 5 statutory components."""

    overall_grade: CoverageGrade
    grade_reason: str
    component_grades: dict[str, CoverageGrade]
    binding_components: list[str]


def evaluate_coverage_grade(
    *,
    matched_obs: int,
    contributing_cells: int,
    thin_cell_share: float,
    surrogate_share: float,
    spliced_share: float,
) -> GradeResult:
    """Apply strict worst-of statutory grading across the 5 coverage components."""

    def grade_gte(val: int, a: int, b: int, c: int) -> CoverageGrade:
        if val >= a:
            return "A"
        if val >= b:
            return "B"
        if val >= c:
            return "C"
        return "D"

    def grade_lte(val: float, a: float, b: float, c: float) -> CoverageGrade:
        if val <= a + 1e-12:
            return "A"
        if val <= b + 1e-12:
            return "B"
        if val <= c + 1e-12:
            return "C"
        return "D"

    comp_grades: dict[str, CoverageGrade] = {
        "matched_obs": grade_gte(matched_obs, 500, 200, 50),
        "contributing_cells": grade_gte(contributing_cells, 30, 15, 5),
        "thin_cell_share": grade_lte(thin_cell_share, 0.10, 0.25, 0.50),
        "surrogate_share": grade_lte(surrogate_share, 0.05, 0.25, 0.60),
        "spliced_share": grade_lte(spliced_share, 0.10, 0.30, 0.60),
    }

    worst_rank = max(GRADE_ORDER[g] for g in comp_grades.values())
    overall: CoverageGrade = next(g for g, r in GRADE_ORDER.items() if r == worst_rank)
    binding = [k for k, g in comp_grades.items() if g == overall]

    if overall == "A":
        reason = "All 5 coverage components satisfy Grade A thresholds (>=500 obs, >=30 cells)."
    else:
        labels = {
            "matched_obs": f"Matched observations ({matched_obs})",
            "contributing_cells": f"Contributing cells ({contributing_cells})",
            "thin_cell_share": f"Thin-cell share ({thin_cell_share:.2f})",
            "surrogate_share": f"Surrogate share ({surrogate_share:.2f})",
            "spliced_share": f"Spliced share ({spliced_share:.2f})",
        }
        joined = ", ".join(labels[b] for b in binding)
        reason = f"Worst-of rule: {joined} binds overall grade at {overall}."

    return GradeResult(
        overall_grade=overall,
        grade_reason=reason,
        component_grades=comp_grades,
        binding_components=binding,
    )


def bilateral_jevons_log(
    cells_base: dict[int, CellObs],
    cells_curr: dict[int, CellObs],
) -> float | None:
    """Compute route-HT-weighted bilateral Jevons log-relative ln(I_{curr} / I_{base}) on matched cells."""
    matched_ids = set(cells_base.keys()) & set(cells_curr.keys())
    if not matched_ids:
        return None

    by_route: dict[str, list[float]] = {}
    route_weights: dict[str, float] = {}
    for cid in matched_ids:
        c0 = cells_base[cid]
        c1 = cells_curr[cid]
        if c0.geom_mean <= 0 or c1.geom_mean <= 0:
            continue
        by_route.setdefault(c1.route_id, []).append(math.log(c1.geom_mean / c0.geom_mean))
        route_weights[c1.route_id] = c1.ht_weight

    if not by_route:
        return None

    total_w = sum(route_weights.values())
    if total_w <= 0:
        return float(np.mean([v for vals in by_route.values() for v in vals]))

    return sum((route_weights[r] / total_w) * float(np.mean(vals)) for r, vals in by_route.items())


def compute_window_geks_logs(
    periods: Sequence[str],
    period_cells: dict[str, dict[int, CellObs]],
) -> dict[str, float]:
    """Compute multilateral GEKS log-index levels relative to periods[0] inside one window."""
    if not periods:
        return {}
    n = len(periods)
    if n == 1:
        return {periods[0]: 0.0}

    # Build skew-symmetric pairwise bilateral log matrix D[i, j] = ln J_{i -> j}
    # and solve least squares: min sum_{(i,j)} (g_j - g_i - D[i,j])^2 with g_0 = 0.
    # For a complete graph this equals the exact GEKS formula! And it gracefully handles missing links.
    rows: list[np.ndarray] = []
    rhs: list[float] = []
    for i in range(n):
        for j in range(i + 1, n):
            d_ij = bilateral_jevons_log(period_cells[periods[i]], period_cells[periods[j]])
            if d_ij is None:
                continue
            row = np.zeros(n - 1, dtype=float)
            if i > 0:
                row[i - 1] = -1.0
            row[j - 1] = 1.0
            rows.append(row)
            rhs.append(d_ij)

    if not rows:
        return {p: 0.0 for p in periods}

    A = np.vstack(rows)
    b = np.array(rhs, dtype=float)
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    levels = {periods[0]: 0.0}
    for idx in range(1, n):
        levels[periods[idx]] = float(sol[idx - 1])
    return levels


def compute_rolling_geks(
    ordered_periods: Sequence[str],
    period_cells: dict[str, dict[int, CellObs]],
    *,
    window_length: int = 13,
    splice_method: SpliceMethod = "mean_splice",
) -> dict[str, float]:
    """Compute rolling GEKS-Jevons index (base=100.0 at ordered_periods[0]) with chosen splice."""
    active_periods = [p for p in ordered_periods if period_cells.get(p)]
    if not active_periods:
        return {}

    log_index: dict[str, float] = {}
    prev_window_logs: dict[str, float] | None = None

    for t_idx, p_curr in enumerate(active_periods):
        start_idx = max(0, t_idx - window_length + 1)
        window = active_periods[start_idx : t_idx + 1]
        w_logs = compute_window_geks_logs(window, period_cells)

        if t_idx == 0:
            log_index[p_curr] = 0.0
            prev_window_logs = w_logs
            continue

        if len(window) < window_length and start_idx == 0:
            # Expanding initial window anchored at base period 0
            log_index[p_curr] = w_logs[p_curr]
            prev_window_logs = w_logs
            continue

        p_prev = active_periods[t_idx - 1]
        if splice_method == "movement_splice":
            log_index[p_curr] = log_index[p_prev] + (w_logs[p_curr] - w_logs[p_prev])
        elif splice_method == "window_splice":
            anchor = window[0]
            log_index[p_curr] = log_index[anchor] + (w_logs[p_curr] - w_logs[anchor])
        else:
            # Mean splice across all overlapping periods between previous window and current window
            overlap = [p for p in window[:-1] if prev_window_logs is not None and p in prev_window_logs and p in log_index]
            if not overlap:
                log_index[p_curr] = log_index[p_prev] + (w_logs[p_curr] - w_logs[p_prev])
            else:
                candidates = [
                    log_index[p_s] + (w_logs[p_curr] - w_logs[p_s])
                    for p_s in overlap
                ]
                log_index[p_curr] = float(np.mean(candidates))

        prev_window_logs = w_logs

    return {p: round(100.0 * math.exp(val), 4) for p, val in log_index.items()}


def compute_tpd_index(
    ordered_periods: Sequence[str],
    period_cells: dict[str, dict[int, CellObs]],
) -> dict[str, float]:
    """Compute Time Product Dummy (WLS regression: ln(p_{c,t}) = alpha_c + delta_t + eps)."""
    active_periods = [p for p in ordered_periods if period_cells.get(p)]
    if not active_periods:
        return {}
    if len(active_periods) == 1:
        return {active_periods[0]: 100.0}

    all_cells = sorted({cid for p in active_periods for cid in period_cells[p].keys()})
    cell_idx = {cid: i for i, cid in enumerate(all_cells)}
    period_idx = {p: i for i, p in enumerate(active_periods)}

    n_cells = len(all_cells)
    n_periods = len(active_periods)

    # Parameter vector: [alpha_0 .. alpha_{C-1}, delta_1 .. delta_{T-1}] (delta_0 = 0)
    n_params = n_cells + (n_periods - 1)
    obs_rows: list[tuple[int, int, float, float]] = []

    for p in active_periods:
        t_i = period_idx[p]
        for cid, c in period_cells[p].items():
            if c.geom_mean <= 0:
                continue
            weight = math.sqrt(max(c.ht_weight, 1e-6) * max(c.obs_count, 1))
            obs_rows.append((cell_idx[cid], t_i, math.log(c.geom_mean), weight))

    if not obs_rows:
        return {}

    X = np.zeros((len(obs_rows), n_params), dtype=float)
    y = np.zeros(len(obs_rows), dtype=float)
    for row_i, (c_i, t_i, log_p, w) in enumerate(obs_rows):
        X[row_i, c_i] = w
        if t_i > 0:
            X[row_i, n_cells + (t_i - 1)] = w
        y[row_i] = w * log_p

    sol, *_ = np.linalg.lstsq(X, y, rcond=None)
    result = {active_periods[0]: 100.0}
    for t_i in range(1, n_periods):
        delta = float(sol[n_cells + (t_i - 1)])
        result[active_periods[t_i]] = round(100.0 * math.exp(delta), 4)
    return result


def compute_naive_index(
    ordered_periods: Sequence[str],
    period_raw_prices: dict[str, list[float]],
) -> dict[str, float]:
    """Compute unadjusted arithmetic mean price index (explicitly 'Not fit for use')."""
    active = [p for p in ordered_periods if period_raw_prices.get(p)]
    if not active:
        return {}
    base_mean = float(np.mean(period_raw_prices[active[0]]))
    if base_mean <= 0:
        return {}
    return {
        p: round(100.0 * (float(np.mean(period_raw_prices[p])) / base_mean), 4)
        for p in active
    }


def bootstrap_geks_ci(
    ordered_periods: Sequence[str],
    period_cells: dict[str, dict[int, CellObs]],
    target_period: str,
    *,
    point_estimate: float | None = None,
    n_boot: int = 200,
    seed: int = 2026056,
) -> tuple[float | None, float | None]:
    """Fast route-clustered bootstrap 95% CI for GEKS-Jevons at target_period."""
    active_periods = [p for p in ordered_periods if period_cells.get(p)]
    if target_period not in active_periods:
        return (None, None)
    base_period = active_periods[0]
    if target_period == base_period:
        return (100.0, 100.0)

    cells_t = period_cells.get(target_period, {})
    cells_0 = period_cells.get(base_period, {})
    routes = sorted({c.route_id for c in cells_t.values()})
    if len(routes) < 3:
        return (None, None)

    # Precompute route-level log relatives against base (or fallback to previous period)
    t_idx = active_periods.index(target_period)
    ref_period = base_period if any(cid in cells_0 for cid in cells_t) else active_periods[t_idx - 1]
    cells_ref = period_cells.get(ref_period, {})

    route_log_rels: list[tuple[float, float]] = []
    for r in routes:
        matched = [
            math.log(c.geom_mean / cells_ref[cid].geom_mean)
            for cid, c in cells_t.items()
            if c.route_id == r and cid in cells_ref and cells_ref[cid].geom_mean > 0 and c.geom_mean > 0
        ]
        if matched:
            w = next(c.ht_weight for c in cells_t.values() if c.route_id == r)
            route_log_rels.append((float(np.mean(matched)), max(w, 1e-6)))

    if len(route_log_rels) < 3:
        return (None, None)

    vals = np.array([x[0] for x in route_log_rels], dtype=float)
    wts = np.array([x[1] for x in route_log_rels], dtype=float)
    center_val = point_estimate if point_estimate is not None else 100.0 * math.exp(float(np.sum(vals * wts) / np.sum(wts)))
    mean_log = float(np.sum(vals * wts) / np.sum(wts))

    rng = np.random.default_rng(seed)
    n_r = len(route_log_rels)
    idx_matrix = rng.integers(0, n_r, size=(n_boot, n_r))
    boot_logs = np.sum(vals[idx_matrix] * wts[idx_matrix], axis=1) / np.sum(wts[idx_matrix], axis=1)
    # Center bootstrap deviations around the GEKS point estimate
    samples = center_val * np.exp(boot_logs - mean_log)
    lo = float(np.percentile(samples, 2.5))
    hi = float(np.percentile(samples, 97.5))
    return (round(lo, 2), round(hi, 2))
