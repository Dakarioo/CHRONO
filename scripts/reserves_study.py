"""Follow-up of two reserves of the phase 02: noisy points and convergence of the searches.

``noise`` studies what brings the lap time of a track given by noisy points closer to the exact one:
denser points, repeated surveys, or a correction of the bias by simulating the noise again. It also
measures what is left without any noise, and what one percent of curvature costs to each car.

``search`` compares, on the same problems, the starting points of the search of a trajectory, its
length, and two ways of spending the same number of evaluations. ``gradient`` checks the derivatives
on which the searches rely, and how much they jump.

Usage: ``uv run python scripts/reserves_study.py noise|search|gradient [DIRECTORY]``
"""

from __future__ import annotations

import csv
import os
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from chrono import Environment, SimulationSettings, load_track, load_vehicle, simulate_lap
from chrono.optimization.methods import Search, minimise_curvature, minimise_with_metric
from chrono.optimization.objectives import LapTime
from chrono.optimization.problem import TrajectoryProblem
from chrono.optimization.trajectory import _search_lap_time
from chrono.physics.selection import create_dynamics
from chrono.simulation.speed_profile import solve_closed_profile
from chrono.tracks import SplineCenterline, Track
from chrono.tracks.smoothing import smooth_points

OUTPUT = "reports/benchmarks/phase_03"
WORKERS = min(16, os.cpu_count() or 1)

# Noise ----------------------------------------------------------------------------------------

VEHICLES = ("club_sport", "touring_race", "prototype")
#: Seeds of ``point_noise_study.py``: the first row is the measure of the phase 02 again.
SEEDS = tuple(range(5, 15))
NOISE_M = 0.05
#: Spacing of the points (m), number of surveys averaged, copies of the bias correction. No survey
#: stands for exact points, smoothed as if they were noisy.
SURVEYS = (
    (15.0, 1, 0),
    (15.0, 1, 6),
    (15.0, 2, 0),
    (15.0, 4, 0),
    (10.0, 1, 0),
    (5.0, 1, 0),
    (15.0, 0, 0),
    (5.0, 0, 0),
)
STEP = SimulationSettings(step_m=1.0)


def _times(points: np.ndarray, noise: float) -> np.ndarray:
    track = Track("noisy", "Bruité", SplineCenterline(smooth_points(points, noise)))
    return np.array(
        [simulate_lap(load_vehicle(v), track, settings=STEP).lap_time_s for v in VEHICLES]
    )


def noisy_case(case: tuple[float, int, int, int]) -> list[float]:
    """Lap times of the three cars on one noisy survey of the track ``fast``."""
    spacing, surveys, copies, seed = case
    line = load_track("fast").centerline
    count = round(line.length_m / spacing)
    nodes = line.evaluate(line.length_m / count * np.arange(count))
    points = np.column_stack([nodes.x, nodes.y])
    if not surveys:
        return [float(value) for value in _times(points, NOISE_M)]
    generator = np.random.default_rng(seed)
    noise = NOISE_M / np.sqrt(surveys)
    points = points + np.mean(
        [generator.normal(0.0, NOISE_M, points.shape) for _ in range(surveys)], 0
    )
    found = _times(points, noise)
    if copies:
        # The smoothed line plays the exact one: what a new noise adds to it is taken off.
        base = SplineCenterline(smooth_points(points, noise))
        nodes = base.evaluate(base.length_m / count * np.arange(count))
        clean = np.column_stack([nodes.x, nodes.y])
        again = [
            _times(clean + generator.normal(0.0, noise, clean.shape), noise) for _ in range(copies)
        ]
        found = 2.0 * found - np.mean(again, axis=0)
    return [float(value) for value in found]


def study_noise(output: Path) -> None:
    exact = [
        simulate_lap(load_vehicle(v), load_track("fast"), settings=STEP).lap_time_s
        for v in VEHICLES
    ]
    cases = [(*s, seed) for s in SURVEYS for seed in (SEEDS if s[1] else SEEDS[:1])]
    with ProcessPoolExecutor(WORKERS) as pool:
        times = dict(zip(cases, pool.map(noisy_case, cases), strict=True))
    rows = []
    for spacing, surveys, copies in SURVEYS:
        runs = np.array([v for k, v in times.items() if k[:3] == (spacing, surveys, copies)])
        for vehicle, reference, column in zip(VEHICLES, exact, runs.T, strict=True):
            gaps = 100.0 * (column / reference - 1.0)
            rows.append(
                {
                    "spacing_m": spacing,
                    "surveys": surveys,
                    "bias_correction_copies": copies,
                    "vehicle": vehicle,
                    "median_gap_percent": float(np.median(gaps)),
                    "min_gap_percent": float(gaps.min()),
                    "max_gap_percent": float(gaps.max()),
                    "laps_within_0.3_percent": int((np.abs(gaps) <= 0.3).sum()),
                    "runs": len(gaps),
                }
            )
    write(output / "reserve_noise.csv", rows)
    write(output / "reserve_curvature.csv", curvature_sensitivity(exact))


def curvature_sensitivity(exact: list[float]) -> list[dict[str, Any]]:
    """Change of the lap time when the curvature is wrong by 1 % everywhere."""
    mesh = load_track("fast").mesh(STEP.step_m)
    rows = []
    for name, reference in zip(VEHICLES, exact, strict=True):
        dynamics = create_dynamics(load_vehicle(name), Environment(), STEP.physics_model)
        for share in (0.01, -0.01):
            bent = mesh.curvature_1pm * (1.0 + share)
            lap = solve_closed_profile(dynamics, bent, mesh.step_m, STEP).total_time_s
            rows.append(
                {
                    "vehicle": name,
                    "curvature_change_percent": 100.0 * share,
                    "lap_time_change_percent": 100.0 * (lap / reference - 1.0),
                }
            )
    return rows


# Searches -------------------------------------------------------------------------------------

CASES = (
    ("fast", "touring_race"),
    ("fast", "prototype"),
    ("fast", "club_sport"),
    ("technical", "touring_race"),
    ("technical", "prototype"),
    ("oval", "touring_race"),
)
LONG, USUAL = 600, 300


def _function(track: str, vehicle: str, spacing: float = 20.0, step: float = 2.0) -> LapTime:
    problem = TrajectoryProblem(load_track(track), spacing_m=spacing, step_m=step)
    return LapTime(problem, load_vehicle(vehicle))


def _start(problem: TrajectoryProblem, name: str) -> np.ndarray:
    smooth = minimise_curvature(problem).unknowns
    if name == "curvature":
        return smooth
    if name == "centerline":
        return problem.clip(np.zeros(problem.size))
    return problem.clip(smooth + np.random.default_rng(0).normal(0.0, 1.0, problem.size))


def _from(name: str) -> Callable[[str, str], list[Search]]:
    def search(track: str, vehicle: str) -> list[Search]:
        function = _function(track, vehicle)
        start = _start(function.problem, name)
        return [minimise_with_metric(function, function.problem, start, max_evaluations=LONG)]

    return search


def _phase_02(track: str, vehicle: str) -> list[Search]:
    """The search of the phase 02: three short starts, then the best one goes on."""
    function = _function(track, vehicle)
    problem, share = function.problem, USUAL // 6
    parts = [
        minimise_with_metric(function, problem, _start(problem, name), max_evaluations=share)
        for name in ("curvature", "centerline", "disturbed")
    ]
    best = min(parts, key=lambda part: part.value)
    left = USUAL - sum(part.evaluations for part in parts)
    return [*parts, minimise_with_metric(function, problem, best.unknowns, max_evaluations=left)]


def _phase_03(track: str, vehicle: str) -> list[Search]:
    """The search of ``optimize_trajectory`` now: each start in turn, until it converges."""
    function = _function(track, vehicle)
    smooth = _start(function.problem, "curvature")
    parts = list(_search_lap_time(function, smooth, USUAL, 0).values())
    # The best part last: it is the one whose convergence counts.
    return sorted(parts, key=lambda part: -part.value)


def _refined(track: str, vehicle: str) -> list[Search]:
    """Few unknowns first, then twice as many from the trajectory found."""
    coarse = _function(track, vehicle, spacing=40.0)
    first = minimise_with_metric(
        coarse, coarse.problem, _start(coarse.problem, "curvature"), max_evaluations=USUAL // 3
    )
    fine = _function(track, vehicle)
    many, few = fine.problem.size, coarse.problem.size
    at = np.arange(many) / many * few
    start = fine.problem.clip(np.interp(at, np.arange(few), first.unknowns, period=few))
    rest = USUAL - first.evaluations
    return [first, minimise_with_metric(fine, fine.problem, start, max_evaluations=rest)]


SEARCHES: dict[str, Callable[[str, str], list[Search]]] = {
    "from_curvature": _from("curvature"),
    "from_centerline": _from("centerline"),
    "from_disturbed": _from("disturbed"),
    "three_short_starts": _phase_02,
    "starts_in_turn": _phase_03,
    "coarse_then_fine": _refined,
}


def _search(job: tuple[str, str, str]) -> dict[str, Any]:
    method, track, vehicle = job
    started = time.perf_counter()
    parts = SEARCHES[method](track, vehicle)
    last = parts[-1]
    history = [value for part in parts for value in part.history]
    best = np.minimum.accumulate(history)

    def after(count: int) -> float | None:
        return float(best[count - 1]) if len(best) >= count else None

    return {
        "track": track,
        "vehicle": vehicle,
        "method": method,
        "evaluations": len(history),
        "converged": last.converged,
        "after_100_s": after(100),
        "after_200_s": after(200),
        "after_300_s": after(300) or (float(best[-1]) if len(best) < 300 else None),
        "after_450_s": after(450) or (float(best[-1]) if len(best) < 450 else None),
        "final_s": last.value,
        "seconds": time.perf_counter() - started,
    }


def study_search(output: Path) -> None:
    jobs = [(method, *case) for case in CASES for method in SEARCHES]
    # The longest first, so that no worker ends alone.
    jobs.sort(key=lambda job: (job[1] != "fast", not job[0].startswith("from")))
    with ProcessPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(_search, jobs))
    rows.sort(key=lambda row: (CASES.index((row["track"], row["vehicle"])), row["method"]))
    write(output / "reserve_search.csv", rows)


# Gradient -------------------------------------------------------------------------------------


def _gradient(case: tuple[str, str]) -> list[dict[str, Any]]:
    """Derivatives against finite differences, and their change after a tiny displacement."""
    function = _function(*case)
    problem = function.problem
    generator = np.random.default_rng(1)
    smooth = _start(problem, "curvature")
    improved = minimise_with_metric(function, problem, smooth, max_evaluations=60).unknowns
    rows = []
    for place, unknowns in (("start", smooth), ("after_60", improved)):
        value, gradient = function(unknowns)
        errors, changes = [], []
        for _ in range(12):
            way = generator.normal(size=problem.size)
            way /= np.abs(way).max()
            both = [function(unknowns + side * 1e-5 * way)[0] for side in (1.0, -1.0)]
            slope = (both[0] - both[1]) / 2e-5
            errors.append(abs(slope - gradient @ way) / np.linalg.norm(gradient))
            moved = function(unknowns + 1e-2 * way)[1]
            changes.append(np.linalg.norm(moved - gradient) / np.linalg.norm(gradient))
        rows.append(
            {
                "track": case[0],
                "vehicle": case[1],
                "place": place,
                "lap_time_s": value,
                "median_relative_error": float(np.median(errors)),
                "largest_relative_error": float(np.max(errors)),
                "median_change_after_1_cm": float(np.median(changes)),
                "largest_change_after_1_cm": float(np.max(changes)),
            }
        )
    return rows


def study_gradient(output: Path) -> None:
    with ProcessPoolExecutor(len(CASES)) as pool:
        rows = [row for part in pool.map(_gradient, CASES) for row in part]
    write(output / "reserve_gradient.csv", rows)


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            shown = {k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()}
            writer.writerow(shown)
            print(*shown.values(), sep="\t")


def main() -> None:
    studies = {"noise": study_noise, "search": study_search, "gradient": study_gradient}
    if len(sys.argv) < 2 or sys.argv[1] not in studies:
        raise SystemExit(__doc__)
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(variable, "1")
    studies[sys.argv[1]](Path(sys.argv[2] if len(sys.argv) > 2 else OUTPUT))


if __name__ == "__main__":
    main()
