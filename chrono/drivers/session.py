"""Sessions: several laps of one driver, with their statistics."""

from __future__ import annotations

import csv
import dataclasses
import hashlib
import json
import logging
import platform
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, get_args

import numpy as np

from chrono._version import DRIVER_MODEL_VERSION, DRIVER_SCHEMA_VERSION, __version__
from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError, ExportError
from chrono.drivers.driving import Drive, Event, EventKind, drive_lap
from chrono.drivers.model import Driver, check_seed
from chrono.drivers.plan import DrivingPlan
from chrono.drivers.telemetry import DRIVER_CHANNELS, SAMPLING_S, DriverTelemetry, build_telemetry
from chrono.physics.environment import Environment
from chrono.simulation.lap import simulate_lap
from chrono.simulation.settings import SimulationSettings
from chrono.telemetry.result import LapResult
from chrono.tracks.model import LapPath
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

Kept = Literal["none", "best", "all"]
#: Quantiles of the lap times given in the statistics.
QUANTILES = (0.05, 0.25, 0.75, 0.95)


@dataclass(frozen=True, slots=True)
class DrivenLap:
    """One lap of a session."""

    #: Rank in the session, from 1. With the seed, it fixes all the random draws of the lap.
    number: int
    #: ``None`` for a lap that was given up.
    lap_time_s: float | None
    sector_times_s: tuple[float, ...]
    events: tuple[Event, ...]
    max_speed_mps: float
    #: Root mean square distance to the reference line.
    rms_deviation_m: float

    @property
    def completed(self) -> bool:
        return self.lap_time_s is not None

    @property
    def valid(self) -> bool:
        """Completed without leaving the track."""
        return self.completed and all(event.kind != EventKind.OFF_TRACK for event in self.events)

    @property
    def errors(self) -> int:
        """Number of corners where something went wrong."""
        return len({event.corner for event in self.events})


@dataclass(frozen=True, eq=False)
class SessionResult:
    """Laps of one driver with one car on one line."""

    driver: Driver
    seed: int
    time_step_s: float
    #: Lap of the engine, that is to say of a perfect driver.
    reference: LapResult
    laps: tuple[DrivenLap, ...]
    #: Distances of the ends of the sectors along the line.
    sector_ends_m: tuple[float, ...]
    compute_time_s: float
    plan: DrivingPlan = dataclasses.field(repr=False)

    @property
    def session_id(self) -> str:
        """Hash of the inputs and of the versions: same inputs, same identifier."""
        inputs = {
            "simulation_id": self.reference.simulation_id,
            "driver_model_version": DRIVER_MODEL_VERSION,
            "driver": self.driver.to_dict(),
            "seed": self.seed,
            "laps": len(self.laps),
            "time_step_s": self.time_step_s,
            "sectors": len(self.sector_ends_m),
        }
        text = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    @property
    def valid_laps(self) -> tuple[DrivenLap, ...]:
        return tuple(lap for lap in self.laps if lap.valid)

    @property
    def lap_times_s(self) -> np.ndarray:
        """Times of the valid laps, on which all the statistics are computed."""
        return np.array([lap.lap_time_s for lap in self.valid_laps], dtype=np.float64)

    @property
    def best_lap(self) -> DrivenLap | None:
        """Fastest valid lap, if there is one."""
        return min(self.valid_laps, key=lambda lap: lap.lap_time_s or 0.0, default=None)

    @property
    def mean_lap_time_s(self) -> float | None:
        times = self.lap_times_s
        return float(times.mean()) if len(times) else None

    def telemetry(self, number: int) -> DriverTelemetry:
        """Telemetry of one lap. The lap is driven again, identically."""
        if not 1 <= number <= len(self.laps):
            raise ConfigurationError(f"tour {number} absent d'une session de {len(self.laps)}")
        return build_telemetry(self.plan, self._drive(number, record=True))

    def _drive(self, number: int, *, record: bool) -> Drive:
        return _drive(
            self.plan, self.seed, number, self.time_step_s, self.sector_ends_m, record=record
        )

    def statistics(self) -> dict[str, Any]:
        """Lap times of the valid laps, errors of all the laps."""
        times = self.lap_times_s
        spread = len(times) > 1
        best = self.best_lap
        events = Counter(event.kind for lap in self.laps for event in lap.events)
        result: dict[str, Any] = {
            "laps": len(self.laps),
            "completed_laps": sum(lap.completed for lap in self.laps),
            "valid_laps": len(times),
            "reference_lap_time_s": self.reference.lap_time_s,
            "best_lap": best.number if best else None,
            "best_s": float(times.min()) if best else None,
            "mean_s": self.mean_lap_time_s,
            "median_s": float(np.median(times)) if best else None,
            "std_s": float(times.std(ddof=1)) if spread else None,
            "quantiles_s": {f"{q:g}": float(np.quantile(times, q)) for q in QUANTILES}
            if best
            else {},
            "mean_gap_s": float(times.mean()) - self.reference.lap_time_s if best else None,
            "distribution": _histogram(times),
            "events": {kind.value: events[kind] for kind in EventKind},
            "laps_with_errors": sum(lap.errors > 0 for lap in self.laps),
            "errors": sum(lap.errors for lap in self.laps),
            "sectors": [],
        }
        if best:
            sectors = np.array([lap.sector_times_s for lap in self.valid_laps])
            result["sectors"] = [
                {
                    "end_m": end,
                    "best_s": float(column.min()),
                    "mean_s": float(column.mean()),
                    "std_s": float(column.std(ddof=1)) if spread else None,
                }
                for end, column in zip(self.sector_ends_m, sectors.T, strict=True)
            ]
            result["sum_of_best_sectors_s"] = float(sectors.min(axis=0).sum())
        return result

    def summary(self) -> dict[str, Any]:
        """Content of ``session.json``, without the runtime section."""
        reference = self.reference
        return {
            "format": "chrono-session",
            "version": DRIVER_SCHEMA_VERSION,
            "chrono_version": __version__,
            "physics_model_version": reference.physics_model_version,
            "driver_model_version": DRIVER_MODEL_VERSION,
            "session_id": self.session_id,
            "reference_simulation_id": reference.simulation_id,
            "driver": self.driver.to_dict(),
            "seed": self.seed,
            "vehicle": reference.vehicle.to_dict(),
            **reference.track.describe(),
            "environment": dataclasses.asdict(reference.environment),
            "settings": dataclasses.asdict(reference.settings)
            | {"time_step_s": self.time_step_s, "sampling_s": SAMPLING_S},
            "statistics": self.statistics(),
            "telemetry": {"columns": [channel._asdict() for channel in DRIVER_CHANNELS]},
        }

    def export(self, directory: str | Path, *, telemetry: Kept = "best") -> Path:
        """Write ``session.json``, ``laps.csv``, ``events.csv`` and the telemetry of some laps.

        The telemetry of the lap 7 is written in ``lap_007.csv``.
        """
        if telemetry not in get_args(Kept):
            raise ConfigurationError(f"telemetry : {', '.join(get_args(Kept))} attendu")
        directory = Path(directory)
        runtime = {
            "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "compute_time_s": self.compute_time_s,
            "python": platform.python_version(),
            "numpy": np.__version__,
        }
        sectors = [f"sector_{i + 1}_s" for i in range(len(self.sector_ends_m))]
        header = ["lap", "lap_time_s", *sectors, "completed", "valid", "errors"]
        rows = []
        for lap in self.laps:
            times = [f"{value:.6f}" for value in lap.sector_times_s]
            times += [""] * (len(sectors) - len(times))
            total = "" if lap.lap_time_s is None else f"{lap.lap_time_s:.6f}"
            rows.append(
                [
                    lap.number,
                    total,
                    *times,
                    int(lap.completed),
                    int(lap.valid),
                    lap.errors,
                    f"{lap.max_speed_mps:.4f}",
                    f"{lap.rms_deviation_m:.4f}",
                ]
            )
        events = [
            [
                lap.number,
                event.corner,
                event.kind.value,
                f"{event.distance_m:.2f}",
                f"{event.value:.4f}",
            ]
            for lap in self.laps
            for event in lap.events
        ]
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(
                self.summary() | {"runtime": runtime}, ensure_ascii=False, indent=2, allow_nan=False
            )
            (directory / "session.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            _write_rows(directory / "laps.csv", [*header, "max_speed_mps", "rms_deviation_m"], rows)
            _write_rows(
                directory / "events.csv", ["lap", "corner", "kind", "distance_m", "value"], events
            )
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        best = self.best_lap
        numbers = {
            "none": [],
            "best": [best.number] if best else [],
            "all": [lap.number for lap in self.laps],
        }[telemetry]
        for number in numbers:
            self.telemetry(number).write(directory / f"lap_{number:03d}.csv")
        return directory


def simulate_session(
    vehicle: Vehicle,
    track: LapPath,
    driver: Driver,
    laps: int = 10,
    *,
    seed: int | None = None,
    sectors: int = 3,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
    time_step_s: float = 0.01,
) -> SessionResult:
    """Drive several flying laps. ``track`` is a track or a trajectory, as for ``simulate_lap``.

    Tyres, fuel and weather do not change. The laps are independent: the lap ``n`` only depends on
    the inputs, on the seed (by default the one of the driver) and on ``n``. The sectors have equal
    lengths along the line, since the tracks do not define any.
    """
    started = time.perf_counter()
    seed = driver.seed if seed is None else seed
    check_seed("seed", seed)
    for name, value, highest in (("laps", laps, 10_000), ("sectors", sectors, 50)):
        check_number(name, value, ge=1, le=highest)
        if not isinstance(value, int):
            raise ConfigurationError(f"{name} : entier attendu, reçu {value!r}")
    check_number("time_step_s", time_step_s, gt=0, le=0.05)
    environment, settings = environment or Environment(), settings or SimulationSettings()
    reference = simulate_lap(vehicle, track, environment=environment, settings=settings)
    plan = DrivingPlan(vehicle, track, driver, environment, settings)
    length = plan.mesh.step_m * len(plan.mesh.distance_m)
    ends = tuple(length * (i + 1) / sectors for i in range(sectors))
    driven = []
    for number in range(1, laps + 1):
        drive = _drive(plan, seed, number, time_step_s, ends, record=False)
        driven.append(
            DrivenLap(
                number=number,
                lap_time_s=drive.lap_time_s,
                sector_times_s=drive.sector_times_s,
                events=drive.events,
                max_speed_mps=drive.max_speed_mps,
                rms_deviation_m=drive.rms_deviation_m,
            )
        )
    result = SessionResult(
        driver=driver,
        seed=seed,
        time_step_s=time_step_s,
        reference=reference,
        laps=tuple(driven),
        sector_ends_m=ends,
        compute_time_s=time.perf_counter() - started,
        plan=plan,
    )
    logger.info(
        "%s, %s sur %s : %d tours, %d valides, calcul en %.1f s",
        driver.id,
        vehicle.id,
        track.id,
        laps,
        len(result.valid_laps),
        result.compute_time_s,
    )
    return result


def _drive(
    plan: DrivingPlan,
    seed: int,
    number: int,
    time_step_s: float,
    ends: tuple[float, ...],
    *,
    record: bool,
) -> Drive:
    generator = np.random.default_rng(np.random.SeedSequence([seed, number]))
    return drive_lap(
        plan, plan.intend(generator), time_step_s=time_step_s, sectors=ends, record=record
    )


def _histogram(times: np.ndarray) -> dict[str, list[float]]:
    if len(times) < 2:
        return {"edges_s": [], "counts": []}
    counts, edges = np.histogram(times, bins=min(20, max(5, round(len(times) ** 0.5))))
    return {"edges_s": edges.tolist(), "counts": counts.tolist()}


def _write_rows(path: Path, header: list[str], rows: list[list[Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
