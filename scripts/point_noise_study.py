"""Effect of noisy reference points on the lap time, with several ways of handling the noise.

The exact centerline of a bundled track is sampled at regular intervals and disturbed with a known
Gaussian noise, then rebuilt with each method. The laps are compared with the exact centerline.

Methods:

* ``interpolation``: spline through the points, the default behaviour of the engine;
* ``regularised``: smoothing spline of the engine, noise known (``points_noise_m``);
* ``regularised_auto``: same spline, noise estimated by cross-validation;
* ``corridor``: smoothest line whose points stay within 2 σ of the measured ones;
* ``piecewise``: curvature that varies linearly by pieces, found by a sparse (L1) fit.

The first three belong to the engine. The last two are kept here for comparison only.

Usage: ``uv run python scripts/point_noise_study.py [reports/benchmarks]``
"""

from __future__ import annotations

import csv
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.linalg import solve
from scipy.optimize import lsq_linear

from chrono import SimulationSettings, load_track, load_vehicle, simulate_lap
from chrono.telemetry import LapResult
from chrono.tracks import SplineCenterline, Track
from chrono.tracks.smoothing import smooth_points

SETTINGS = SimulationSettings(step_m=1.0)
VEHICLES = ("club_sport", "touring_race", "prototype")
#: Track, spacing of the points (m), noise (m). The seeds differ from those of the development.
CASES = (
    ("fast", 15.0, 0.0),
    ("fast", 15.0, 0.02),
    ("fast", 15.0, 0.05),
    ("fast", 15.0, 0.10),
    ("oval", 15.0, 0.05),
    ("technical", 5.0, 0.02),
    ("technical", 5.0, 0.05),
)
SEEDS = range(5, 15)


def periodic_difference(count: int, step: float) -> np.ndarray:
    """Matrix of the second derivative on a uniform periodic grid."""
    identity = np.eye(count)
    shifted = np.roll(identity, 1, axis=1) + np.roll(identity, -1, axis=1)
    return np.asarray((shifted - 2.0 * identity) / step**2)


def corridor(points: np.ndarray, noise: float) -> np.ndarray:
    """Lateral shifts of at most 2 σ that minimise the variations of the curvature."""
    line = SplineCenterline(points)
    count = len(points)
    tangent = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    normal = np.column_stack([-tangent[:, 1], tangent[:, 0]]) / np.hypot(*tangent.T)[:, None]
    third = periodic_difference(count, line.length_m / count)
    third = np.roll(third, -1, axis=0) - third
    matrix = np.vstack([third * normal[:, 0], third * normal[:, 1]])
    target = -np.concatenate([third @ points[:, 0], third @ points[:, 1]])
    scale = 1.0 / np.abs(matrix).max()
    shift = lsq_linear(matrix * scale, target * scale, bounds=(-2 * noise, 2 * noise)).x
    return np.asarray(points + shift[:, None] * normal)


def piecewise(points: np.ndarray, noise: float) -> np.ndarray:
    """Sparse changes of the slope of the curvature, by iteratively reweighted least squares."""
    base = smooth_points(points, noise)
    count = 2 * len(points)
    for _ in range(2):
        line = SplineCenterline(base)
        h = line.length_m / count
        grid = line.evaluate(h * np.arange(count))
        nodes = np.column_stack([grid.x, grid.y])
        normal = np.column_stack([-np.sin(grid.heading), np.cos(grid.heading)])
        # Curvilinear position and lateral error of each measured point.
        position = h * ((points[:, None] - nodes[None]) ** 2).sum(axis=2).argmin(axis=1)
        for _ in range(4):
            foot = line.evaluate(np.mod(position, line.length_m))
            dx, dy = points[:, 0] - foot.x, points[:, 1] - foot.y
            position = position + dx * np.cos(foot.heading) + dy * np.sin(foot.heading)
        error = -dx * np.sin(foot.heading) + dy * np.cos(foot.heading)
        cardinal = CubicSpline(
            h * np.arange(count + 1), np.vstack([np.eye(count), np.eye(count)[:1]]), 0, "periodic"
        )(np.mod(position, line.length_m))
        second = periodic_difference(count, h)
        kinks = h * second @ (second + np.diag(grid.curvature**2))
        initial = h * second @ grid.curvature
        weight, freedom = np.ones(count), 0
        data, target_vector = cardinal.T @ cardinal, cardinal.T @ error
        for _ in range(8):
            penalty = (kinks.T * weight) @ kinks
            low, high = 0.0, 60.0
            target = noise**2 * max(0.3, 1.0 - freedom / len(points))
            while high - low > 0.1:
                middle = 0.5 * (low + high)
                shift = solve(
                    data + np.exp(middle) * penalty,
                    target_vector - np.exp(middle) * kinks.T @ (weight * initial),
                    assume_a="pos",
                )
                if np.mean((cardinal @ shift - error) ** 2) > target:
                    high = middle
                else:
                    low = middle
            change = np.abs(kinks @ shift + initial)
            weight = 1.0 / np.hypot(change, 3e-3 * change.max())
            weight /= weight.mean()
            active = change > 0.05 * change.max()
            freedom = 2 * int((active & ~np.roll(active, 1)).sum())
        base = nodes + shift[:, None] * normal
    return np.asarray(base)


METHODS = {
    "interpolation": lambda points, _: points,
    "regularised": smooth_points,
    "regularised_auto": lambda points, _: smooth_points(points, None),
    "corridor": corridor,
    "piecewise": piecewise,
}


def braking_zones(result: LapResult) -> int:
    braking = result.telemetry["longitudinal_acceleration_mps2"][:-1] < -1.0
    return int((braking & ~np.roll(braking, 1)).sum())


def run(case: tuple[str, float, float, str, int]) -> list[tuple[float, int]]:
    """Lap time and number of braking zones of each vehicle."""
    name, spacing, noise, method, seed = case
    line = load_track(name).centerline
    count = round(line.length_m / spacing)
    nodes = line.evaluate(line.length_m / count * np.arange(count))
    points = np.column_stack([nodes.x, nodes.y])
    points = points + np.random.default_rng(seed).normal(0.0, noise, points.shape)
    track = Track("noisy", "Bruité", SplineCenterline(METHODS[method](points, noise)))
    laps = [simulate_lap(load_vehicle(v), track, settings=SETTINGS) for v in VEHICLES]
    return [(lap.lap_time_s, braking_zones(lap)) for lap in laps]


def main() -> None:
    # One thread per process: the matrices are small and the cases already run in parallel.
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(variable, "1")
    cases = [
        (*case, method, seed)
        for case in CASES
        for method in METHODS
        for seed in (SEEDS if case[2] else [0])
        if case[2] or method == "interpolation"
    ]
    with ProcessPoolExecutor(min(14, os.cpu_count() or 1)) as executor:
        laps = dict(zip(cases, executor.map(run, cases), strict=True))
    rows = []
    for name, spacing, noise in CASES:
        for i, vehicle in enumerate(VEHICLES):
            exact = simulate_lap(load_vehicle(vehicle), load_track(name), settings=SETTINGS)
            for method in METHODS:
                runs = [v[i] for k, v in laps.items() if k[:4] == (name, spacing, noise, method)]
                if not runs:
                    continue
                gaps = [100 * (lap / exact.lap_time_s - 1) for lap, _ in runs]
                rows.append(
                    {
                        "track": name,
                        "spacing_m": spacing,
                        "noise_m": noise,
                        "vehicle": vehicle,
                        "method": method,
                        "runs": len(runs),
                        "median_gap_percent": round(statistics.median(gaps), 3),
                        "min_gap_percent": round(min(gaps), 3),
                        "max_gap_percent": round(max(gaps), 3),
                        "median_braking_zones": statistics.median(zones for _, zones in runs),
                        "exact_braking_zones": braking_zones(exact),
                    }
                )
                print(*rows[-1].values(), sep="\t")
    if len(sys.argv) > 1:
        path = Path(sys.argv[1]) / "point_noise.csv"
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
