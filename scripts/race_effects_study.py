"""What the models of the races do, measured on many races. Nothing here is a calibration.

* ``dispersion``: spread of the laps of the four racing drivers, alone, without any traffic;
* ``intervals``: how often the 95 % interval of the mean holds the true mean, for these drivers;
* ``wake``: effect of the slipstream on a straight, by distance, offset, power and drag;
* ``slipstream``: effect of its two main coefficients on whole races;
* ``steps``: effect of the period of the decisions and of the time step on whole races;
* ``races``: races of 20 cars and 10 laps, to look for contacts;
* ``full``: classification of the bundled race of 20 cars.

Usage: ``uv run python scripts/race_effects_study.py PART [WORKERS]``
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import csv
import itertools
import sys
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from chrono import (
    CarEntry,
    MultiCarSimulation,
    RaceResult,
    RaceSettings,
    RaceSimulation,
    SimulationSettings,
    Slipstream,
    load_driver,
    load_race,
    load_track,
    load_vehicle,
    simulate_session,
)
from chrono.analysis.statistics import MINIMUM_SAMPLE, mean_interval
from chrono.racing.grid import GridSettings
from chrono.racing.lines import PathGeometry, RaceLines
from chrono.racing.scenarios import Rolling
from chrono.tracks.loader import track_from_dict

Row = dict[str, Any]
OUTPUT = Path("reports/benchmarks/phase_04")
VEHICLES = ("club_sport", "touring_race", "prototype")
DRIVERS = ("racer_steady", "racer_bold", "racer_patient", "racer_rookie")
TRACKS = ("technical", "fast", "oval")
#: Field of the short races: the cars start from the slowest to the fastest.
FIELD, FIELD_LAPS = 8, 4


# Drivers alone ------------------------------------------------------------------------------------


def dispersion(workers: int) -> list[Row]:
    cases = list(itertools.product(DRIVERS, VEHICLES, TRACKS))
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(_dispersion, cases))


def _dispersion(case: tuple[str, str, str]) -> Row:
    driver, vehicle, track = case
    laps = 60
    session = simulate_session(
        load_vehicle(vehicle), load_track(track), load_driver(driver), laps=laps, seed=11
    )
    times = np.array([lap.lap_time_s for lap in session.laps if lap.completed and lap.valid])
    apart = times - times.mean()
    return {
        "driver": driver,
        "vehicle": vehicle,
        "track": track,
        "laps": laps,
        "valid_laps": len(times),
        "mean_s": times.mean(),
        "std_s": times.std(ddof=1),
        "spread_percent": 100 * times.std(ddof=1) / times.mean(),
        "lag_1_correlation": float(apart[1:] @ apart[:-1] / (apart @ apart)),
        "slower_than_engine_percent": 100 * (times.mean() / session.reference.lap_time_s - 1),
    }


def intervals(workers: int) -> list[Row]:
    with ProcessPoolExecutor(min(workers, len(DRIVERS))) as pool:
        return [row for rows in pool.map(_intervals, DRIVERS) for row in rows]


def _intervals(driver: str) -> list[Row]:
    """Cut one very long session into short ones. The mean of all its laps is the true mean."""
    session = simulate_session(
        load_vehicle("touring_race"), load_track("oval"), load_driver(driver), laps=3000, seed=11
    )
    times = np.array([lap.lap_time_s for lap in session.laps if lap.completed and lap.valid])
    rows = []
    for laps in (12, 20, 50):
        short = [times[start : start + laps] for start in range(0, len(times) - laps, 5)]
        for block in sorted({1, 2, laps // MINIMUM_SAMPLE}):
            found = [mean_interval(part, block=block) for part in short]
            known = [interval for interval in found if interval is not None]
            hits = [interval.low <= times.mean() <= interval.high for interval in known]
            rows.append(
                {
                    "driver": driver,
                    "laps": laps,
                    "block": block,
                    "default": block == max(2, laps // MINIMUM_SAMPLE),
                    "sessions": len(known),
                    "coverage": float(np.mean(hits)),
                    "width_s": float(np.mean([i.high - i.low for i in known])),
                }
            )
    return rows


# Slipstream on a straight -------------------------------------------------------------------------

_STRAIGHT_M = 3000.0


def wake(workers: int) -> list[Row]:
    law = Slipstream()
    cases: list[tuple[str, dict[str, float], str, float]] = []
    for vehicle in VEHICLES:
        for gap in (0.0, 5.0, 10.0, 20.0, 30.0, 45.0, 60.0):
            cases.append((vehicle, {}, f"écart {gap:.0f} m", law.drag_share(gap, 0.0, 2.0)))
        for offset in (0.25, 0.5, 0.75, 1.0):
            share = law.drag_share(5.0, 2.0 * offset, 2.0)
            label = f"5 m, décalage {offset:.2f} largeur".replace(".", ",")
            cases.append((vehicle, {}, label, share))
    for factor in (0.7, 1.3):
        for name, path in (
            ("puissance", "engine.max_power_kw"),
            ("traînée", "aerodynamics.drag_coefficient"),
        ):
            for share in (1.0, law.drag_share(5.0, 0.0, 2.0)):
                label = f"{name} × {factor}".replace(".", ",")
                label += ", seule" if share == 1.0 else ", écart 5 m"
                cases.append(("touring_race", {path: factor}, label, share))
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(_straight, cases))
    alone = {(row["vehicle"], row["changes"]): row for row in rows if row["drag_share"] == 1.0}
    for row in rows:
        reference = alone[row["vehicle"], row["changes"]]
        for name in ("speed_600_kmh", "speed_1200_kmh", "speed_2500_kmh"):
            row[f"{name}_gain"] = row[name] - reference[name]
        row["time_2500_gain_s"] = reference["time_2500_s"] - row["time_2500_s"]
    return rows


def _straight(case: tuple[str, dict[str, float], str, float]) -> Row:
    """Speeds and time on a straight, from rest, for a car that keeps a share of its drag."""
    name, factors, label, share = case
    vehicle = load_vehicle(name)
    sheet = vehicle.to_dict()
    changes = {
        path: factor * sheet[path.split(".")[0]][path.split(".")[1]]
        for path, factor in factors.items()
    }
    if changes:
        vehicle = vehicle.with_overrides(changes)
    bend = {"type": "corner", "radius_m": 200.0, "angle_deg": 180.0}
    track = track_from_dict(
        {
            "id": "straights",
            "name": "Lignes droites",
            "width_m": 12.0,
            "segments": [{"type": "straight", "length_m": _STRAIGHT_M}, bend] * 2,
        }
    )
    settings = SimulationSettings(step_m=2.0)
    lines = RaceLines(PathGeometry(track, settings.step_m), 2.0)
    simulation = MultiCarSimulation(
        [CarEntry(vehicle, track, load_driver("reference"))],
        interactions=Rolling(lines, share, slot=(lines.AXIS, -5.0)),
        settings=settings,
    )
    places = simulation.run(until_s=90.0).cars[0].positions
    row: Row = {
        "vehicle": name,
        "case": label,
        "changes": ", ".join(f"{path} × {factor}" for path, factor in factors.items()),
        "drag_share": share,
    }
    for place in (600.0, 1200.0, 2500.0):
        row[f"speed_{place:.0f}_kmh"] = 3.6 * float(
            np.interp(place, places.progress_m, places.speed_mps)
        )
    row["time_2500_s"] = float(np.interp(2500.0, places.progress_m, places.time_s))
    return row


# Races --------------------------------------------------------------------------------------------


def _race(track: str, seed: int, settings: RaceSettings, count: int, laps: int) -> RaceResult:
    race = RaceSimulation(track, laps, seed, settings=settings)
    for k in range(count):
        # From the slowest to the fastest: the most difficult order.
        race.add_entry(VEHICLES[3 * k // count], DRIVERS[k % 4], k + 1)
    return race.run()


def describe(result: RaceResult) -> Row:
    counts = result.statistics
    tries = counts["attempts"]
    kinds = Counter(attempt.kind for attempt in result.attempts)
    return {
        "attempts": len(result.attempts),
        "straight": kinds["straight"],
        "braking": kinds["braking"],
        **tries,
        "lapping_attempts": counts["lapping_attempts"],
        "contacts": counts["contacts"],
        "closest_m": counts["closest_m"],
        "safety_braking": counts["safety_braking"],
        "off_track": counts["off_track"],
        "finished": counts["finished"],
        "classified": sum(line.position is not None for line in result.classification),
        "retired": counts["retired"],
        "simulated_s": result.cars.clock_s,
        "compute_s": result.compute_time_s,
    }


def _short(case: tuple[str, int, dict[str, Any], Row]) -> tuple[Row, list[int]]:
    track, seed, options, label = case
    result = _race(track, seed, RaceSettings(**options), FIELD, FIELD_LAPS)
    winner = result.classification[0]
    row = {"track": track, "seed": seed, **label, "winner_s": winner.total_time_s}
    return row | describe(result), [line.number for line in result.classification]


def _short_races(cases: list[tuple[dict[str, Any], Row]], workers: int) -> list[Row]:
    """The same races with each setting. The first setting is the reference."""
    races = list(itertools.product(TRACKS, (1, 2, 3)))
    jobs = [(*race, options, label) for options, label in cases for race in races]
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(_short, jobs))
    usual = {(row["track"], row["seed"]): order for row, order in done[: len(races)]}
    for row, order in done:
        before = usual[row["track"], row["seed"]]
        row["moved_places"] = sum(abs(before.index(n) - k) for k, n in enumerate(order))
    return [row for row, _ in done]


def slipstream(workers: int) -> list[Row]:
    pairs = [(0.3, 60.0), (0.0, 60.0), (0.15, 60.0), (0.45, 60.0), (0.3, 30.0), (0.3, 100.0)]
    return _short_races(
        [
            (
                {"slipstream": Slipstream(reduction=reduction, length_m=length)},
                {"reduction": reduction, "length_m": length},
            )
            for reduction, length in pairs
        ],
        workers,
    )


def steps(workers: int) -> list[Row]:
    pairs = [(0.1, 0.01), (0.01, 0.01), (0.05, 0.01), (0.2, 0.01), (0.5, 0.01), (0.1, 0.005)]
    pairs.append((0.1, 0.02))
    return _short_races(
        [
            (
                {"decision_period_s": period, "time_step_s": dt},
                {"decision_period_s": period, "time_step_s": dt},
            )
            for period, dt in pairs
        ],
        workers,
    )


def races(workers: int) -> list[Row]:
    jobs = list(itertools.product(TRACKS, (1, 2, 3), (1, 2)))
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(_long, jobs))


def _long(case: tuple[str, int, int]) -> Row:
    track, seed, columns = case
    settings = RaceSettings(grid=GridSettings(columns=columns))
    result = _race(track, seed, settings, 20, 10)
    return {"track": track, "seed": seed, "columns": columns} | describe(result)


def full(workers: int) -> list[Row]:
    del workers
    result = load_race("full_race").run()
    print(result.digest, result.statistics)
    # Rounded once, to the thousandth: the file only keeps six digits.
    return [
        {k: round(v, 3) if isinstance(v, float) else v for k, v in line.to_dict().items()}
        for line in result.classification
    ]


def write(path: Path, rows: Iterable[Row]) -> None:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()})


def main() -> None:
    parts = {
        "dispersion": dispersion,
        "intervals": intervals,
        "wake": wake,
        "slipstream": slipstream,
        "steps": steps,
        "races": races,
        "full": full,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in parts:
        raise SystemExit(__doc__)
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else max(1, (os.cpu_count() or 2) // 2)
    write(OUTPUT / f"race_{sys.argv[1]}.csv", parts[sys.argv[1]](workers))


if __name__ == "__main__":
    main()
