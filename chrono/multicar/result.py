"""Laps and positions of several cars, on their common clock and in their common frame."""

from __future__ import annotations

import csv
import dataclasses
import json
import platform
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from chrono._version import MULTICAR_FORMAT_VERSION, __version__
from chrono.analysis.session import SessionData
from chrono.core.errors import ConfigurationError, ExportError
from chrono.drivers.car import CarStatus, Drive
from chrono.drivers.model import Driver
from chrono.drivers.plan import DrivingPlan
from chrono.drivers.session import TRACE_SAMPLING_S, DrivenLap, track_corner
from chrono.drivers.telemetry import build_telemetry
from chrono.physics.environment import Environment
from chrono.simulation.lap import simulate_lap
from chrono.simulation.settings import SimulationSettings
from chrono.telemetry.result import LapResult
from chrono.telemetry.schema import Channel
from chrono.telemetry.trace import LapContext, LapTrace, engine_context, lap_trace
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import TrackLayout
from chrono.tracks.model import LapPath, Track
from chrono.vehicles.model import Vehicle

MULTICAR_CHANNELS: tuple[Channel, ...] = (
    Channel("time_s", "s", "Horloge commune, nulle au départ des premières voitures"),
    Channel("car", "", "Identifiant de la voiture"),
    Channel("lap", "1", "Tour en cours, à partir de 1 ; l'élan appartient au premier"),
    Channel("x_m", "m", "Position X de la voiture"),
    Channel("y_m", "m", "Position Y de la voiture"),
    Channel("track_distance_m", "m", "Position le long de l'axe du circuit, commune aux voitures"),
    Channel("lateral_offset_m", "m", "Écart à l'axe du circuit, positif à gauche"),
    Channel("progress_m", "m", "Position le long de l'axe depuis le départ, tours compris"),
    Channel("driven_m", "m", "Distance réellement parcourue par la voiture"),
    Channel("speed_mps", "m/s", "Vitesse"),
    Channel("acceleration_mps2", "m/s²", "Accélération longitudinale"),
    Channel("heading_rad", "rad", "Cap de la voiture, sens trigonométrique depuis l'axe X"),
)


@dataclass(frozen=True, eq=False)
class Positions:
    """States of one car at regular times, from its start to its end."""

    time_s: FloatArray
    lap: NDArray[np.intp]
    x_m: FloatArray
    y_m: FloatArray
    track_distance_m: FloatArray
    lateral_offset_m: FloatArray
    progress_m: FloatArray
    driven_m: FloatArray
    heading_rad: FloatArray
    speed_mps: FloatArray
    acceleration_mps2: FloatArray


@dataclass(frozen=True, eq=False)
class CarResult:
    """What one car did."""

    id: str
    #: Same identifier as the one of the same car driven alone.
    run_id: str
    vehicle: Vehicle
    path: LapPath
    driver: Driver
    seed: int
    start_delay_s: float
    status: CarStatus
    #: Laps that ended, given up or not. The lap in progress at an early stop is not one of them.
    laps: tuple[DrivenLap, ...]
    #: Time on the common clock when each lap began.
    lap_starts_s: tuple[float, ...]
    #: Raw laps, if the telemetry was kept.
    drives: tuple[Drive, ...] = dataclasses.field(repr=False)
    positions: Positions = dataclasses.field(repr=False)
    plan: DrivingPlan = dataclasses.field(repr=False)
    layout: TrackLayout | None = dataclasses.field(repr=False)
    sector_ends_m: tuple[float, ...] = ()

    @property
    def completed_laps(self) -> int:
        return sum(lap.completed for lap in self.laps)

    @property
    def finish_s(self) -> float | None:
        """Common clock when the car completed its last lap, ``None`` if it did not finish."""
        last = self.laps[-1] if self.laps else None
        if self.status is not CarStatus.FINISHED or last is None or last.lap_time_s is None:
            return None
        return self.lap_starts_s[-1] + last.lap_time_s

    @property
    def total_time_s(self) -> float | None:
        """Time from the first crossing of the start line to the finish."""
        end = self.finish_s
        return None if end is None else end - self.lap_starts_s[0]

    def progress_at(self, time_s: float) -> float | None:
        """Progress at an instant, ``None`` before the start. It stays the last one at the end."""
        place = self.positions
        if not len(place.time_s) or time_s < place.time_s[0]:
            return None
        return float(np.interp(time_s, place.time_s, place.progress_m))

    def time_at(self, progress_m: FloatArray | float) -> FloatArray:
        """Common clock when the car reached each progress, ``nan`` if it never did."""
        place = self.positions
        # A car that slides may stand still along the centerline, never go backwards for long.
        reached = np.maximum.accumulate(place.progress_m)
        return np.asarray(np.interp(progress_m, reached, place.time_s, left=np.nan, right=np.nan))


@dataclass(frozen=True, eq=False)
class MultiCarResult:
    """Cars that shared a clock and a track."""

    track: Track
    #: Laps that each car had to drive.
    laps: int
    clock_s: float
    time_step_s: float
    sampling_s: float
    environment: Environment
    settings: SimulationSettings
    cars: tuple[CarResult, ...]
    compute_time_s: float
    #: Whether the cars had an effect on one another: only in a race.
    interactions: bool = False

    def car(self, name: str) -> CarResult:
        for car in self.cars:
            if car.id == name:
                return car
        raise ConfigurationError(f"voiture « {name} » absente de la simulation")

    # Order --------------------------------------------------------------------------------------

    def progress_order(self, time_s: float | None = None) -> tuple[str, ...]:
        """Cars from the first to the last: who has covered the most of the track, laps included.

        The cars that have finished stand first, in the order of their finish. Those that have not
        started are left out. By default, at the end of the simulation.
        """
        now = self.clock_s if time_s is None else time_s
        keys: dict[str, tuple[int, float]] = {}
        for car in self.cars:
            progress, finish = car.progress_at(now), car.finish_s
            if progress is None:
                continue
            over = finish is not None and finish <= now
            keys[car.id] = (0, finish) if over and finish is not None else (1, -progress)
        return tuple(sorted(keys, key=lambda name: keys[name]))

    def spatial_order(self, time_s: float) -> tuple[tuple[str, float], ...]:
        """Cars met along the track from the start line, whatever their lap, with their positions.

        It says who is where, not who leads: the first one may be a lap behind.
        """
        found = []
        for car in self.cars:
            progress = car.progress_at(time_s)
            if progress is not None and time_s <= car.positions.time_s[-1]:
                found.append((car.id, progress % self.track.length_m))
        return tuple(sorted(found, key=lambda item: item[1]))

    def gap_s(self, ahead: str, behind: str, progress_m: FloatArray | float) -> FloatArray:
        """Time between two cars at the same places: positive when ``behind`` comes later."""
        return self.car(behind).time_at(progress_m) - self.car(ahead).time_at(progress_m)

    # Analysis -----------------------------------------------------------------------------------

    @cached_property
    def _engines(self) -> dict[str, LapResult]:
        return {}

    def _engine(self, car: CarResult) -> LapResult:
        """Lap of the engine for the car, computed when it is needed."""
        if car.id not in self._engines:
            self._engines[car.id] = simulate_lap(
                car.vehicle, car.path, environment=self.environment, settings=self.settings
            )
        return self._engines[car.id]

    def session(self, name: str) -> SessionData:
        """Laps of one car, for the analyses, the diagnostics and the engineer.

        The laps follow one another: they are not independent, and the intervals take it into
        account. The telemetry is only there if the simulation kept it.
        """
        car = self.car(name)
        if not car.laps:
            raise ConfigurationError(f"voiture « {name} » : aucun tour terminé")
        engine = self._engine(car)
        context = dataclasses.replace(
            engine_context(engine),
            driver_id=car.driver.id,
            kind="driver",
            run_id=car.run_id,
            driver_model_version=car.driver.model_version,
            layout=car.layout,
            valid=None,
        )
        return SessionData(
            label=f"{car.driver.name}, {car.vehicle.name}",
            context=context,
            laps=car.laps,
            sector_ends_m=car.sector_ends_m,
            engine_lap_time_s=engine.lap_time_s,
            engine=lap_trace(engine, "moteur"),
            independent=False,
            driver=car.driver.to_dict(),
            seed=car.seed,
            _traces={
                lap.number: self._trace(car, lap, drive, context)
                for lap, drive in zip(car.laps, car.drives, strict=False)
                if lap.completed
            },
        )

    @staticmethod
    def _trace(car: CarResult, lap: DrivenLap, drive: Drive, context: LapContext) -> LapTrace:
        own = dataclasses.replace(context, lap=lap.number, valid=lap.valid)
        telemetry = build_telemetry(car.plan, drive, TRACE_SAMPLING_S, own)
        return lap_trace(telemetry, f"{car.id}, tour {lap.number}")

    # Export -------------------------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """Content of ``multicar.json``, without the runtime section."""
        return {
            "format": "chrono-multicar",
            "version": MULTICAR_FORMAT_VERSION,
            "chrono_version": __version__,
            "interactions": self.interactions,
            **self.track.describe(),
            "environment": self.environment.to_dict(),
            "settings": dataclasses.asdict(self.settings)
            | {"time_step_s": self.time_step_s, "sampling_s": self.sampling_s},
            "laps": self.laps,
            "clock_s": self.clock_s,
            "progress_order": list(self.progress_order()),
            "cars": [self._describe(car) for car in self.cars],
            "columns": [channel._asdict() for channel in MULTICAR_CHANNELS],
        }

    @staticmethod
    def _describe(car: CarResult) -> dict[str, Any]:
        path: Mapping[str, Any] = car.path.describe()
        return {
            "id": car.id,
            "run_id": car.run_id,
            "status": car.status.value,
            "vehicle": car.vehicle.to_dict(),
            "driver": car.driver.to_dict(),
            "physics_model_version": car.plan.dynamics.model_version,
            "driver_model_version": car.driver.model_version,
            "seed": car.seed,
            "start_delay_s": car.start_delay_s,
            "trajectory": path.get("trajectory"),
            "completed_laps": car.completed_laps,
            "finish_s": car.finish_s,
            "total_time_s": car.total_time_s,
            "layout": car.layout.to_dict() if car.layout else None,
        }

    def export(self, directory: str | Path, *, positions: bool = True) -> Path:
        """Write ``multicar.json``, ``positions.csv``, ``laps.csv`` and ``events.csv``.

        A race writes its positions itself: it knows more about them.
        """
        directory = Path(directory)
        runtime = {
            "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "compute_time_s": self.compute_time_s,
            "python": platform.python_version(),
            "numpy": np.__version__,
        }
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(
                self.summary() | {"runtime": runtime}, ensure_ascii=False, indent=2, allow_nan=False
            )
            (directory / "multicar.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            if positions:
                self._write_positions(directory / "positions.csv")
            self._write_laps(directory / "laps.csv")
            _write(
                directory / "events.csv",
                ["car", "lap", "corner", "kind", "distance_m", "value", "track_corner"],
                [
                    [
                        car.id,
                        lap.number,
                        event.corner,
                        event.kind.value,
                        f"{event.distance_m:.2f}",
                        f"{event.value:.4f}",
                        track_corner(car.plan, car.layout, event) or "",
                    ]
                    for car in self.cars
                    for lap in car.laps
                    for event in lap.events
                ],
            )
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory

    def _write_positions(self, path: Path) -> None:
        """One row for each car and each instant, in the order of time."""
        rows: list[tuple[float, int, list[Any]]] = []
        for rank, car in enumerate(self.cars):
            place = car.positions
            columns = [
                getattr(place, channel.name).tolist()
                for channel in MULTICAR_CHANNELS
                if channel.name != "car"
            ]
            for time, *others in zip(*columns, strict=True):
                lap, *values = others
                texts = [f"{time:.10g}", car.id, lap, *(f"{value:.10g}" for value in values)]
                rows.append((time, rank, texts))
        rows.sort(key=lambda row: row[:2])
        _write(path, [channel.name for channel in MULTICAR_CHANNELS], [row[2] for row in rows])

    def _write_laps(self, path: Path) -> None:
        count = max(len(car.sector_ends_m) for car in self.cars)
        header = ["car", "lap", "start_s", "lap_time_s"]
        header += [f"sector_{i + 1}_s" for i in range(count)]
        rows = []
        for car in self.cars:
            for lap, start in zip(car.laps, car.lap_starts_s, strict=True):
                times = [f"{value:.6f}" for value in lap.sector_times_s]
                rows.append(
                    [
                        car.id,
                        lap.number,
                        f"{start:.6f}",
                        "" if lap.lap_time_s is None else f"{lap.lap_time_s:.6f}",
                        *times,
                        *[""] * (count - len(times)),
                        int(lap.completed),
                        int(lap.valid),
                        lap.errors,
                    ]
                )
        _write(path, [*header, "completed", "valid", "errors"], rows)


def _write(path: Path, header: list[str], rows: list[list[Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
