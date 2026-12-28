"""Durations, memory and files of the races. Run it alone: nothing else should use the processor.

* ``cars``: preparation and race, from 2 to 20 cars, then the race of 20 cars and 10 laps;
* ``parts``: share of each part of the calculation. The clocks slow the race down: only the shares
  are kept;
* ``memory``: largest memory of the process, with and without the telemetry of the laps;
* ``files``: duration and size of each format of the positions, for 20 cars and 10 laps;
* ``environment``: machine and versions.

Usage: ``uv run python scripts/benchmark_phase_04.py cars|parts|memory|files|environment [DIR]``
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import csv
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import scipy

import chrono
from chrono import RaceResult, RaceSettings, RaceSimulation, load_race, read_race
from chrono._version import DRIVER_MODEL_VERSION, PHYSICS_MODEL_VERSION, RACE_MODEL_VERSION
from chrono.racing import control, monitor, observation, tactics

Row = dict[str, Any]
OUTPUT = Path("reports/benchmarks/phase_04")
COUNTS = (2, 4, 8, 12, 20)
LAPS = 3
CARS = ("prototype", "touring_race", "club_sport")
DRIVERS = ("racer_steady", "racer_bold", "racer_patient", "racer_rookie")


def field(
    count: int, laps: int = LAPS, *, settings: RaceSettings | None = None, telemetry: bool = False
) -> RaceSimulation:
    race = RaceSimulation("technical", laps, 1, settings=settings, telemetry=telemetry)
    for k in range(count):
        race.add_entry(CARS[k % 3], DRIVERS[k % 4], k + 1)
    return race


def car_steps(result: RaceResult) -> float:
    """Number of steps of the physics, summed over the cars."""
    steps = sum(float(car.positions.time_s[-1]) for car in result.cars.cars)
    return steps / float(result.config["settings"]["time_step_s"])


def show(row: Row) -> Row:
    print(*(f"{v:.4g}" if isinstance(v, float) else v for v in row.values()), sep="\t", flush=True)
    return row


def cars() -> list[Row]:
    rows = []
    cases = [(count, LAPS, partial_field(count)) for count in COUNTS]
    cases.append((20, 10, lambda: load_race("full_race")))
    for count, laps, build in cases:
        results = [build().run() for _ in range(3)]
        if len({result.digest for result in results}) != 1:
            raise SystemExit("the same race gave different results")
        run = statistics.median(result.compute_time_s for result in results)
        first = results[0]
        rows.append(
            show(
                {
                    "track": first.cars.track.id,
                    "cars": count,
                    "laps": laps,
                    "repeats": len(results),
                    "preparation_s": statistics.median(r.preparation_s for r in results),
                    "race_s": run,
                    "race_min_s": min(r.compute_time_s for r in results),
                    "race_max_s": max(r.compute_time_s for r in results),
                    "simulated_s": first.cars.clock_s,
                    "times_real_time": first.cars.clock_s / run,
                    "race_per_car_s": run / count,
                    "microseconds_per_car_and_step": 1e6 * run / car_steps(first),
                    "attempts": len(first.attempts),
                    "contacts": len(first.contacts),
                }
            )
        )
    return rows


def partial_field(count: int) -> Callable[[], RaceSimulation]:
    return lambda: field(count)


class Clocks:
    """Time spent in each part, without the one of the parts that it calls."""

    def __init__(self) -> None:
        self.own: Counter[str] = Counter()
        self.calls: Counter[str] = Counter()
        self._open: list[list[Any]] = []

    def watch(self, owner: Any, name: str, part: str) -> None:
        """Replace a function by the same one, timed."""
        function = getattr(owner, name)

        def timed(*args: Any, **options: Any) -> Any:
            self._open.append([part, 0.0])
            started = time.perf_counter()
            try:
                return function(*args, **options)
            finally:
                lasted = time.perf_counter() - started
                _, inside = self._open.pop()
                self.own[part] += lasted - inside
                self.calls[part] += 1
                if self._open:
                    self._open[-1][1] += lasted

        setattr(owner, name, timed)


#: Function to time, and part to which it belongs.
PARTS = (
    (control.RaceControl, "decide", "suivi : états, limites, relevés"),
    (control.RaceControl, "_limit", "distances de suivi"),
    (control.RaceControl, "_share", "aspiration"),
    (control.RaceControl, "settle", "chronométrage, classement, événements"),
    (control.RaceControl, "standings", "chronométrage, classement, événements"),
    (observation.Field, "__init__", "détection des voisins"),
    (observation.Field, "ahead", "détection des voisins"),
    (observation.Field, "around", "détection des voisins"),
    (tactics.Tactics, "decide", "décisions tactiques"),
    (tactics, "foresee", "prévision des dépassements"),
    (monitor.ContactMonitor, "record", "surveillance des chevauchements"),
    (monitor.ContactMonitor, "finish", "surveillance des chevauchements"),
)


def parts() -> list[Row]:
    clocks = Clocks()
    for owner, name, part in PARTS:
        clocks.watch(owner, name, part)
    rows = []
    for count in COUNTS:
        clocks.own.clear()
        clocks.calls.clear()
        result = field(count).run()
        total, steps = result.compute_time_s, car_steps(result)
        shares = {"physique et pilotage": total - sum(clocks.own.values()), **clocks.own}
        for part in sorted(shares, key=lambda name: -shares[name]):
            rows.append(
                show(
                    {
                        "cars": count,
                        "part": part,
                        "share": shares[part] / total,
                        "seconds": shares[part],
                        "calls": clocks.calls.get(part, ""),
                        "microseconds_per_car_and_step": 1e6 * shares[part] / steps,
                    }
                )
            )
    return rows


def peak_memory_mb() -> float:
    """Largest memory that this process ever used."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = (
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                *(
                    (name, ctypes.c_size_t)
                    for name in (
                        "PeakWorkingSetSize",
                        "WorkingSetSize",
                        "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage",
                        "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage",
                        "PagefileUsage",
                        "PeakPagefileUsage",
                    )
                ),
            )

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.K32GetProcessMemoryInfo.argtypes = (
            wintypes.HANDLE,
            ctypes.POINTER(Counters),
            wintypes.DWORD,
        )
        if not kernel.K32GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        ):
            raise OSError("memory of the process unknown")
        return float(counters.PeakWorkingSetSize) / 1e6
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 / 1e6


def memory() -> list[Row]:
    """Each race runs in a new process: the largest memory never comes down."""
    rows = []
    for count, laps in (*((count, LAPS) for count in COUNTS), (20, 10)):
        for telemetry in (False, True):
            order = [sys.executable, __file__, "one", str(count), str(laps), str(int(telemetry))]
            done = subprocess.run(  # noqa: S603 - this very script
                order, check=True, capture_output=True, text=True
            )
            before, race, export = map(float, done.stdout.split())
            rows.append(
                show(
                    {
                        "cars": count,
                        "laps": laps,
                        "telemetry": telemetry,
                        "libraries_mb": before,
                        "race_mb": race,
                        "race_and_export_mb": export,
                    }
                )
            )
    return rows


def one(count: int, laps: int, telemetry: bool) -> None:
    before = peak_memory_mb()
    result = field(count, laps, telemetry=telemetry).run()
    after = peak_memory_mb()
    with tempfile.TemporaryDirectory() as folder:
        result.export(folder)
    print(before, after, peak_memory_mb())


def files() -> list[Row]:
    result = load_race("full_race").run()
    rows = []
    for form in ("csv", "csv.gz", "npz", "none"):
        writing, reading = [], []
        for _ in range(3):
            with tempfile.TemporaryDirectory() as folder:
                started = time.perf_counter()
                result.export(folder, positions=form)
                writing.append(time.perf_counter() - started)
                sizes = {path.name: path.stat().st_size for path in Path(folder).iterdir()}
                if form != "none":
                    started = time.perf_counter()
                    count = len(read_race(folder).positions()["time_s"])
                    reading.append(time.perf_counter() - started)
        positions = sizes.pop(f"positions.{form}", 0)
        rows.append(
            show(
                {
                    "positions": form,
                    "rows": count if reading else 0,
                    "positions_mb": positions / 1e6,
                    "other_files_mb": sum(sizes.values()) / 1e6,
                    "export_s": statistics.median(writing),
                    "reading_s": statistics.median(reading) if reading else "",
                }
            )
        )
    for name, size in sorted(sizes.items()):
        print(name, size)
    return rows


def environment(directory: Path) -> None:
    blas = np.show_config(mode="dicts")["Build Dependencies"]["blas"]
    content = {
        "chrono": chrono.__version__,
        "physics_model": PHYSICS_MODEL_VERSION,
        "driver_model": DRIVER_MODEL_VERSION,
        "race_model": RACE_MODEL_VERSION,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "blas": f"{blas['name']} {blas['version']}",
        "system": f"{platform.system()} {platform.release()} {platform.machine()}",
        "processor": platform.processor(),
        "logical_cores": os.cpu_count(),
    }
    text = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
    (directory / "environment.json").write_text(text, encoding="utf-8", newline="\n")


def write(path: Path, rows: list[Row]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()})


def main() -> None:
    known = {"cars": cars, "parts": parts, "memory": memory, "files": files}
    if sys.argv[1:2] == ["one"]:
        one(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "1")
        return
    if len(sys.argv) < 2 or sys.argv[1] not in {*known, "environment"}:
        raise SystemExit(__doc__)
    directory = Path(sys.argv[2]) if len(sys.argv) > 2 else OUTPUT
    directory.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "environment":
        environment(directory)
    else:
        write(directory / f"benchmark_{sys.argv[1]}.csv", known[sys.argv[1]]())


if __name__ == "__main__":
    main()
