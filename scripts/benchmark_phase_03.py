"""Durations and memory of the phase 03. Run it alone: nothing else should use the processor.

``history`` measures again the operations of the phase 02. It only uses functions that exist since
the version 0.2.0, so an older checkout gives the comparison: ``PYTHONPATH=OLDER_CHECKOUT``.
``analysis`` and ``cars`` measure what the phase 03 adds, up to twenty cars.

Usage: ``uv run python scripts/benchmark_phase_03.py history|analysis|cars [DIRECTORY]``
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import csv
import statistics
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from chrono import (
    SimulationSettings,
    __version__,
    load_driver,
    load_track,
    load_vehicle,
    simulate_lap,
    simulate_session,
)

Row = dict[str, Any]
OUTPUT = "reports/benchmarks/phase_03"


def measure(
    name: str, case: str, action: Callable[[], object], repeats: int, *, memory: bool = True
) -> Row:
    """Median duration. The memory is traced apart: tracing makes everything slower."""
    durations = []
    for _ in range(repeats):
        started = time.perf_counter()
        action()
        durations.append(time.perf_counter() - started)
    peak: float | str = ""
    if memory:
        tracemalloc.start()
        action()
        peak = tracemalloc.get_traced_memory()[1] / 1e6
        tracemalloc.stop()
    row = {
        "chrono": __version__,
        "operation": name,
        "case": case,
        "median_s": statistics.median(durations),
        "minimum_s": min(durations),
        "repeats": repeats,
        "peak_memory_mb": peak,
    }
    print(*(f"{v:.4g}" if isinstance(v, float) else v for v in row.values()), sep="\t", flush=True)
    return row


def history() -> list[Row]:
    from chrono import Environment
    from chrono.optimization import LapTime, TrajectoryProblem, minimise_curvature

    vehicle, track = load_vehicle("touring_race"), load_track("fast")
    driver = load_driver("attacker")
    settings = SimulationSettings()
    problem = TrajectoryProblem(track)
    start = minimise_curvature(problem).unknowns
    function = LapTime(problem, vehicle, Environment(), settings, penalty=1e4)
    quick = partial(measure, memory=False)
    return [
        quick("tour, modèle 2.0", "fast, pas 0,5 m", partial(simulate_lap, vehicle, track), 9),
        quick("évaluation avec gradient", "fast, pas 2 m", partial(function, start), 15),
        quick(
            "session de 10 tours", "fast", partial(simulate_session, vehicle, track, driver, 10), 5
        ),
        quick(
            "session de 50 tours", "fast", partial(simulate_session, vehicle, track, driver, 50), 3
        ),
    ]


def analysis() -> list[Row]:
    from chrono import (
        analyze_session,
        compare_laps,
        compare_many,
        diagnose_session,
        engineer_report,
        explain_session,
    )
    from chrono.analysis.corners import decompose
    from chrono.telemetry.trace import lap_trace

    vehicle, track = load_vehicle("touring_race"), load_track("technical")
    session = simulate_session(vehicle, track, load_driver("attacker"), laps=100, seed=5)
    short = simulate_session(vehicle, track, load_driver("cautious"), laps=10, seed=5)
    engine = lap_trace(session.reference, "moteur")
    numbers = [lap.number for lap in session.laps if lap.completed]
    traces = [session.trace(number) for number in numbers]
    count = len(traces)
    found = diagnose_session(short)
    with tempfile.TemporaryDirectory() as folder:
        report = engineer_report([short], diagnoses=[found])
        return [
            measure("trace d'un tour piloté", "technical", partial(session.trace, 1), 15),
            measure(
                "comparaison de 2 tours", "1 contre 1", partial(compare_laps, engine, traces[0]), 15
            ),
            measure(
                "comparaison de 100 tours",
                f"{count} contre 1",
                partial(compare_many, traces, engine),
                3,
            ),
            measure(
                "décomposition par phases", "1 contre 1", partial(decompose, engine, traces[0]), 7
            ),
            measure("analyse d'une session", "100 tours", partial(analyze_session, session), 5),
            measure("diagnostic", "10 tours", partial(diagnose_session, short), 5),
            measure(
                "rapport d'ingénieur",
                "1 session de 10 tours, diagnostic fourni",
                partial(engineer_report, [short], diagnoses=[found]),
                5,
            ),
            measure("export du rapport", "JSON et Markdown", partial(report.export, folder), 9),
            measure(
                "analyse contrefactuelle",
                "10 tours, 1 processus",
                partial(explain_session, short),
                1,
                memory=False,
            ),
            measure(
                "analyse contrefactuelle",
                "10 tours, 8 processus",
                partial(explain_session, short, workers=8),
                1,
                memory=False,
            ),
        ]


def cars() -> list[Row]:
    from chrono import CarEntry, MultiCarSimulation

    track = load_track("technical")
    names = ("touring_race", "prototype", "club_sport")
    drivers = ("cautious", "attacker", "erratic")
    rows = []
    for count in (1, 2, 5, 10, 20):
        entries = [
            CarEntry(
                load_vehicle(names[i % 3]),
                track,
                load_driver(drivers[i % 3]),
                id=f"car_{i}",
                seed=i,
            )
            for i in range(count)
        ]
        build = partial(MultiCarSimulation, entries, laps=2)
        case = f"{count} voiture{'s' if count > 1 else ''}"
        rows.append(measure("préparation des voitures", case, build, 3, memory=False))

        durations = []
        for _ in range(3):
            simulation = build()
            started = time.perf_counter()
            result = simulation.run()
            durations.append(time.perf_counter() - started)
        clock = max(float(car.positions.time_s[-1]) for car in result.cars)
        steps = sum(float(car.positions.time_s[-1]) for car in result.cars) / 0.01
        # Only the memory comes from this call: it prepares the cars again.
        rows.append(
            measure("simulation de 2 tours", case, lambda b=build: b().run(), 1)
            | {
                "repeats": len(durations),
                "median_s": statistics.median(durations),
                "minimum_s": min(durations),
                "microseconds_per_car_and_step": 1e6 * statistics.median(durations) / steps,
                "simulated_s": clock,
            }
        )
        print(case, *(f"{value:.3f}" for value in durations), flush=True)
    return rows


def main() -> None:
    parts = {"history": history, "analysis": analysis, "cars": cars}
    if len(sys.argv) < 2 or sys.argv[1] not in parts:
        raise SystemExit(__doc__)
    rows = parts[sys.argv[1]]()
    directory = Path(sys.argv[2] if len(sys.argv) > 2 else OUTPUT)
    directory.mkdir(parents=True, exist_ok=True)
    names = list(dict.fromkeys(name for row in rows for name in row))
    with (directory / f"benchmark_{sys.argv[1]}.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, names, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
