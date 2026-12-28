"""Experiments of the phase 02: physics, trajectories, setups, drivers and robustness.

Writes the tables of ``reports/benchmarks/phase_02`` and the figures of ``reports/figures``.

Usage: ``uv run --extra plots python scripts/driving_study.py [processes]`` (a few minutes).
"""

from __future__ import annotations

import os

# Before NumPy: each process already uses one core.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import csv
import json
import platform
import statistics
import sys
import time
import tracemalloc
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import scipy
from scipy.integrate import trapezoid
from scipy.optimize import minimize

from chrono import (
    Environment,
    LapResult,
    OptimizationResult,
    SessionResult,
    SetupResult,
    SimulationSettings,
    Trajectory,
    Vehicle,
    __version__,
    list_tracks,
    load_driver,
    load_track,
    load_vehicle,
    optimize_setup,
    optimize_trajectory,
    replay_lap,
    simulate_lap,
    simulate_session,
)
from chrono._version import DRIVER_MODEL_VERSION, PHYSICS_MODEL_VERSION
from chrono.optimization import LapTime, TrajectoryProblem, minimise_curvature
from chrono.simulation.lap import create_dynamics
from chrono.simulation.sensitivity import lap_time_gradient
from chrono.simulation.speed_profile import solve_closed_profile
from chrono.tracks.model import LapPath

REPORTS = Path(__file__).parents[1] / "reports"
OUTPUT = REPORTS / "benchmarks" / "phase_02"
VEHICLES = ("club_sport", "touring_race", "prototype")
DRIVERS = ("reference", "cautious", "attacker", "erratic")
CASES = [(track, vehicle) for track in ("oval", "technical", "fast") for vehicle in VEHICLES]
#: Vehicle of the studies that vary one numerical setting at a time.
STUDY_VEHICLE = "touring_race"
LAPS = 100
STEPS = (2.0, 1.0, 0.5, 0.25, 0.125)

Row = dict[str, Any]


def physics(case: tuple[str, str]) -> Row:
    """Model 1.0, model 2.0, and model 2.0 without each of its two new effects."""
    track, vehicle = load_track(case[0]), load_vehicle(case[1])
    constant = {"chassis.tire_load_sensitivity": 0.0}
    rigid = {"chassis.center_of_gravity_height_m": 0.0}
    more = {"aerodynamics.downforce_coefficient": 1.1 * vehicle.aerodynamics.downforce_coefficient}
    row: Row = {"track": case[0], "vehicle": case[1]}
    times = {}
    for label, version in (("model_1", "1.0.0"), ("model_2", "2.0.0")):
        settings = SimulationSettings(physics_model=version)
        lap = simulate_lap(vehicle, track, settings=settings)
        fine = simulate_lap(
            vehicle, track, settings=SimulationSettings(step_m=0.125, physics_model=version)
        )
        longitudinal = lap.telemetry["longitudinal_acceleration_mps2"]
        times[label] = lap.lap_time_s
        row |= {
            f"{label}_lap_time_s": lap.lap_time_s,
            f"{label}_max_speed_mps": lap.max_speed_mps,
            f"{label}_min_speed_mps": lap.min_speed_mps,
            f"{label}_max_acceleration_mps2": float(longitudinal.max()),
            f"{label}_max_deceleration_mps2": float(-longitudinal.min()),
            f"{label}_max_lateral_acceleration_mps2": float(
                np.abs(lap.telemetry["lateral_acceleration_mps2"]).max()
            ),
            # On each segment, then at each node, where the mesh allows a small excess.
            f"{label}_max_grip_usage": float(lap.telemetry["grip_usage"].max()),
            f"{label}_max_nodal_grip_usage": lap.profile.diagnostics.max_nodal_grip_usage,
            f"{label}_max_nodal_grip_usage_fine": fine.profile.diagnostics.max_nodal_grip_usage,
            # The drag does not change: this is the effect of the vertical load alone.
            f"{label}_effect_of_10_percent_downforce_s": simulate_lap(
                vehicle.with_overrides(more), track, settings=settings
            ).lap_time_s
            - lap.lap_time_s,
        }
    row["difference_percent"] = 100 * (times["model_2"] / times["model_1"] - 1)
    row["no_load_sensitivity_s"] = simulate_lap(vehicle.with_overrides(constant), track).lap_time_s
    row["no_load_transfer_s"] = simulate_lap(vehicle.with_overrides(rigid), track).lap_time_s
    return row


def final_drive(job: tuple[str, str, float]) -> Row:
    """Effect of the final drive on acceleration, top speed and lap time, with nothing else."""
    track, name, share = job
    vehicle = load_vehicle(name)
    if vehicle.setup is None:
        raise ValueError(f"{name}: no range for the final drive")
    low, high = vehicle.setup.final_drive_ratio
    ratio = low + share * (high - low)
    car = vehicle.with_setup(final_drive_ratio=ratio)
    dynamics = create_dynamics(car, Environment(), "2.0.0")
    speeds = np.linspace(100 / 3.6, 160 / 3.6, 601)
    slowness = [1 / dynamics.max_acceleration(float(v * v), 0.0) for v in speeds]
    lap = simulate_lap(car, load_track(track))
    return {
        "track": track,
        "vehicle": name,
        "final_drive_ratio": ratio,
        "time_100_to_160_kmh_s": float(trapezoid(slowness, speeds)),
        "vehicle_top_speed_mps": dynamics.top_speed_mps,
        "max_speed_on_track_mps": lap.max_speed_mps,
        "lap_time_s": lap.lap_time_s,
    }


def steering_rate(lap: LapResult, window_s: float = 0.1) -> float:
    """Fastest turn of the front wheels (deg/s), over 0.1 s, if the tyres did not slip.

    The model does not limit it. A line that needs a much higher rate than the track itself could
    not be driven.
    """
    wheelbase = lap.vehicle.chassis.wheelbase_m if lap.vehicle.chassis else 0.0
    angle = np.degrees(np.arctan(wheelbase * lap.telemetry["curvature_1pm"]))
    times = np.arange(0.0, lap.lap_time_s, window_s)
    return float(np.abs(np.diff(np.interp(times, lap.telemetry["time_s"], angle))).max() / window_s)


def lines(case: tuple[str, str]) -> tuple[list[Row], OptimizationResult]:
    """Centerline, minimum curvature and minimum time for one car on one track."""
    vehicle, track = load_vehicle(case[1]), load_track(case[0])
    result = optimize_trajectory(vehicle, track)
    curvature = result.candidates[0].trajectory
    references = {step: _lap(vehicle, track, step).lap_time_s for step in STEPS}
    rows = []
    paths: list[tuple[str, LapPath, int]] = [
        ("centerline", track, 0),
        ("minimum_curvature", curvature, result.candidates[0].evaluations),
        ("minimum_time", result.trajectory, result.evaluations),
    ]
    for method, path, evaluations in paths:
        lap = _lap(vehicle, path, 0.5)
        gain = references[0.5] - lap.lap_time_s
        row: Row = {
            "track": case[0],
            "vehicle": case[1],
            "line": method,
            "lap_time_s": lap.lap_time_s,
            "gain_s": gain,
            "gain_percent": 100 * gain / references[0.5],
            "length_m": path.length_m,
            "max_curvature_1pm": float(np.abs(lap.profile.curvature_1pm).max()),
            "steering_rate_degps": steering_rate(lap),
            "min_edge_distance_m": path.report.min_edge_distance_m
            if isinstance(path, Trajectory)
            else "",
            "evaluations": evaluations,
            "converged": result.converged if method == "minimum_time" else "",
            "search_time_s": result.compute_time_s if method == "minimum_time" else "",
            "replay_difference_s": replay_lap(lap).lap_time_difference_s,
        }
        for step in STEPS:
            row[f"gain_at_{step:g}_m_s"] = references[step] - _lap(vehicle, path, step).lap_time_s
        rows.append(row)
    return rows, result


def setup(job: tuple[str, str, Trajectory | None]) -> tuple[Row, SetupResult]:
    """Setup search on the centerline, or on the line optimised for the initial setup."""
    track, name, line = job
    result = optimize_setup(load_vehicle(name), line or load_track(track))
    row: Row = {"track": track, "vehicle": name, "line": "minimum_time" if line else "centerline"}
    row |= {f"initial_{key}": value for key, value in result.initial.items()}
    row |= {f"best_{key}": value for key, value in result.setup.items()}
    row |= {
        "initial_lap_time_s": result.reference.lap_time_s,
        "best_lap_time_s": result.lap.lap_time_s,
        "gain_s": result.gain_s,
        "confirmed_gain_s": result.confirmation_s[0] - result.confirmation_s[1],
        "initial_max_speed_mps": result.reference.max_speed_mps,
        "best_max_speed_mps": result.lap.max_speed_mps,
        "evaluations": result.evaluations,
        "search_time_s": result.compute_time_s,
        "warnings": " ; ".join(result.warnings),
    }
    return row, result


def session(job: tuple[str, str, Trajectory | None, str]) -> tuple[Row, SessionResult]:
    """One hundred laps of one driver, driven twice to check that they are identical."""
    track, vehicle, line, name = job
    path = line or load_track(track)
    run = partial(simulate_session, load_vehicle(vehicle), path, load_driver(name))
    result = run(LAPS)
    again = run(10)
    data = result.statistics()
    row: Row = {
        "track": track,
        "vehicle": vehicle,
        "line": "minimum_time" if line else "centerline",
        "driver": name,
        "seed": result.seed,
        "engine_s": data["reference_lap_time_s"],
        "best_s": data["best_s"],
        "mean_s": data["mean_s"],
        "median_s": data["median_s"],
        "std_s": data["std_s"],
        "q05_s": data["quantiles_s"].get("0.05"),
        "q95_s": data["quantiles_s"].get("0.95"),
        "mean_gap_s": data["mean_gap_s"],
        "valid_laps": data["valid_laps"],
        "completed_laps": data["completed_laps"],
        **data["events"],
        "largest_sector_std_s": max((s["std_s"] or 0.0 for s in data["sectors"]), default=None),
        "first_10_laps_identical": again.laps == result.laps[:10],
        "compute_time_s": result.compute_time_s,
    }
    return row, result


def search_setting(job: tuple[str, str, Row]) -> Row:
    """Trajectory search with one setting different from the default."""
    track, vehicle, options = job
    result = optimize_trajectory(load_vehicle(vehicle), load_track(track), **options)
    ((setting, value),) = options.items()
    return {
        "track": track,
        "vehicle": vehicle,
        "setting": setting,
        "value": value,
        "unknowns": result.problem.size,
        "lap_time_s": result.lap.lap_time_s,
        "gain_s": result.gain_s,
        "confirmed_gain_s": result.confirmation_s[0] - result.confirmation_s[1],
        "steering_rate_degps": steering_rate(result.lap),
        "converged": result.converged,
        "evaluations": result.evaluations,
        "search_time_s": result.compute_time_s,
    }


def generic_method(track: str) -> Row:
    """Bounded L-BFGS-B of SciPy with the same gradient, start and budget as our method."""
    started = time.perf_counter()
    vehicle = load_vehicle(STUDY_VEHICLE)
    problem = TrajectoryProblem(load_track(track))
    function = LapTime(problem, vehicle, Environment(), SimulationSettings(), penalty=1e4)
    start = minimise_curvature(problem).unknowns
    values: list[float] = []
    best_value, best = np.inf, start

    def evaluate(x: np.ndarray) -> tuple[float, np.ndarray]:
        nonlocal best_value, best
        value, gradient = function(x)
        values.append(value)
        if value < best_value:
            best_value, best = value, x.copy()
        return value, gradient

    bounds = list(zip(*problem.bounds, strict=True))
    minimize(evaluate, start, jac=True, method="L-BFGS-B", bounds=bounds, options={"maxfun": 300})
    lap = _lap(vehicle, problem.trajectory(problem.clip(best), "minimum_time"), 0.5)
    return {
        "track": track,
        "vehicle": STUDY_VEHICLE,
        "setting": "method",
        "value": "L-BFGS-B",
        "unknowns": problem.size,
        "lap_time_s": lap.lap_time_s,
        "gain_s": _lap(vehicle, load_track(track), 0.5).lap_time_s - lap.lap_time_s,
        "confirmed_gain_s": "",
        "steering_rate_degps": steering_rate(lap),
        "converged": len(values) < 300,
        "evaluations": len(values),
        "search_time_s": time.perf_counter() - started,
    }


def driver_step(job: tuple[str, float]) -> Row:
    """Effect of the time step on the perfect driver and on a session with random draws."""
    track, step = job
    vehicle, path = load_vehicle(STUDY_VEHICLE), load_track(track)
    perfect = simulate_session(vehicle, path, load_driver("reference"), 1, time_step_s=step)
    other = simulate_session(vehicle, path, load_driver("cautious"), 20, time_step_s=step)
    return {
        "track": track,
        "vehicle": STUDY_VEHICLE,
        "time_step_s": step,
        "reference_gap_s": (perfect.laps[0].lap_time_s or np.nan) - perfect.reference.lap_time_s,
        "cautious_mean_s": other.mean_lap_time_s,
        "cautious_std_s": other.statistics()["std_s"],
    }


def performance() -> list[Row]:
    """Durations of the basic operations. Run alone, so that nothing else uses the processor."""
    rows = []

    def measure(
        name: str, action: Callable[[], object], repeat: int, case: str, memory: bool = True
    ) -> None:
        durations = []
        for _ in range(repeat):
            started = time.perf_counter()
            action()
            durations.append(time.perf_counter() - started)
        peak: float | str = ""
        if memory:  # Apart, because tracing the memory makes everything several times slower.
            tracemalloc.start()
            action()
            peak = tracemalloc.get_traced_memory()[1] / 1e6
            tracemalloc.stop()
        rows.append(
            {
                "operation": name,
                "case": case,
                "median_s": statistics.median(durations),
                "repeats": repeat,
                "peak_memory_mb": peak,
            }
        )

    vehicle, track = load_vehicle(STUDY_VEHICLE), load_track("fast")
    for model in ("1.0.0", "2.0.0"):
        settings = SimulationSettings(physics_model=model)
        action = partial(simulate_lap, vehicle, track, settings=settings)
        measure(f"tour, modèle {model}", action, 7, "fast, pas 0,5 m")
    mesh = track.mesh(2.0)
    dynamics = create_dynamics(vehicle)
    profile = solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m)
    solve = partial(solve_closed_profile, dynamics, mesh.curvature_1pm, mesh.step_m)
    measure("profil de vitesse", solve, 9, "fast, pas 2 m")
    measure("gradient exact", partial(lap_time_gradient, dynamics, profile), 9, "fast, pas 2 m")
    problem = TrajectoryProblem(track)
    start = minimise_curvature(problem).unknowns
    function = LapTime(problem, vehicle, Environment(), SimulationSettings(), penalty=1e4)
    measure("évaluation de trajectoire", partial(function, start), 9, "fast, pas 2 m, gradient")
    measure("courbure minimale", partial(minimise_curvature, problem), 3, "fast")
    short = load_track("technical")
    action = partial(optimize_trajectory, vehicle, short, max_evaluations=60)
    measure("optimisation, 60 évaluations", action, 1, "technical")
    driver = load_driver("attacker")
    measure("session de 10 tours", partial(simulate_session, vehicle, track, driver, 10), 3, "fast")
    measure(
        "session de 50 tours",
        partial(simulate_session, vehicle, track, driver, 50),
        1,
        "fast",
        memory=False,
    )
    return rows


def environment() -> Row:
    """Hardware and software of the run, without anything that identifies the user."""
    blas = np.show_config(mode="dicts")["Build Dependencies"]["blas"]
    return {
        "chrono": __version__,
        "physics_model": PHYSICS_MODEL_VERSION,
        "driver_model": DRIVER_MODEL_VERSION,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "blas": f"{blas['name']} {blas['version']}",
        "system": f"{platform.system()} {platform.release()} {platform.machine()}",
        "processor": platform.processor(),
        "logical_cores": os.cpu_count(),
    }


def _lap(vehicle: Vehicle, path: LapPath, step_m: float) -> LapResult:
    return simulate_lap(vehicle, path, settings=SimulationSettings(step_m=step_m))


def write(name: str, rows: Sequence[Row]) -> None:
    columns = list(dict.fromkeys(key for row in rows for key in row))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {key: f"{v:.6g}" if isinstance(v, float) else v for key, v in row.items()}
            )
    print(f"{time.perf_counter() - STARTED:6.0f} s  {name}.csv, {len(rows)} lignes", flush=True)


def draw(
    results: dict[tuple[str, str], OptimizationResult],
    setups: Sequence[SetupResult],
    sessions: dict[tuple[str, str], SessionResult],
) -> None:
    from chrono.validation import driving_plots as plots

    figures = {}
    for track in list_tracks():
        result = results[track, STUDY_VEHICLE]
        both = [result.candidates[0].trajectory, result.trajectory]
        figures[f"line_{track}"] = plots.plot_trajectories(both)
        figures[f"line_effect_{track}"] = plots.plot_line_effect(result.reference, result.lap)
    tracks = ("oval", "technical", "fast")
    figures["search"] = plots.plot_search([results[track, STUDY_VEHICLE] for track in tracks])
    names = {name: load_vehicle(name).name for name in VEHICLES}
    figures["setups"] = plots.plot_setups(setups, names)
    figures["drivers"] = plots.plot_drivers(
        [[sessions[track, driver] for driver in DRIVERS[1:]] for track in tracks]
    )
    for name, figure in figures.items():
        figure.savefig(REPORTS / "figures" / f"{name}.png", metadata={"Software": None})
    print(f"{time.perf_counter() - STARTED:6.0f} s  {len(figures)} figures", flush=True)


def main(processes: int) -> None:
    write("performance", performance())
    with ProcessPoolExecutor(processes) as pool:
        first = pool.map(lines, CASES)
        write("physics", list(pool.map(physics, CASES)))
        ratios = [(*case, share) for case in CASES for share in (0.0, 0.25, 0.5, 0.75, 1.0)]
        write("final_drive", list(pool.map(final_drive, ratios)))
        results = {}
        rows = []
        for case, (found, result) in zip(CASES, first, strict=True):
            rows += found
            results[case] = result
        write("trajectories", rows)

        paths = {case: results[case].trajectory for case in CASES}
        # The longest searches first, so that the processes finish together.
        settings: list[tuple[str, str, Row]] = [
            ("fast", vehicle, {"max_evaluations": count})
            for count in (900, 100)
            for vehicle in (STUDY_VEHICLE, "prototype")
        ]
        settings += [
            (track, STUDY_VEHICLE, {name: value})
            for track in ("fast", "technical", "oval")
            for name, values in (
                ("seed", (1, 2, 3)),
                ("spacing_m", (12.0, 15.0, 30.0)),
                ("margin_m", (0.95, 1.5, 2.0)),
            )
            for value in values
        ]
        searches = pool.map(search_setting, settings)
        generic = pool.map(generic_method, ("fast", "technical", "oval"))
        tuned = pool.map(setup, [(*case, line) for case in CASES for line in (None, paths[case])])
        driven = pool.map(
            session,
            [
                (*case, line, driver)
                for case in CASES
                for line in (None, paths[case])
                for driver in DRIVERS
            ],
        )
        steps = pool.map(
            driver_step, [(track, dt) for track in list_tracks() for dt in (0.02, 0.01, 0.005)]
        )
        write("search_settings", [*searches, *generic])
        tuned_results = list(tuned)
        write("setups", [row for row, _ in tuned_results])
        driven_results = list(driven)
        write("drivers", [row for row, _ in driven_results])
        write("driver_time_step", list(steps))

    text = json.dumps(environment(), ensure_ascii=False, indent=2)
    (OUTPUT / "environment.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    draw(
        results,
        [
            result
            for row, result in tuned_results
            if row["track"] == "technical" and row["line"] == "centerline"
        ],
        {
            (row["track"], row["driver"]): result
            for row, result in driven_results
            if row["vehicle"] == STUDY_VEHICLE and row["line"] == "centerline"
        },
    )


STARTED = time.perf_counter()

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else max(1, (os.cpu_count() or 2) - 6))
