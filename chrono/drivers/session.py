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
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, get_args

import numpy as np

from chrono._version import DRIVER_SCHEMA_VERSION, __version__
from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError, ExportError
from chrono.drivers.car import Drive, Event, EventKind
from chrono.drivers.driving import drive_lap
from chrono.drivers.model import Driver, check_seed
from chrono.drivers.pace import lap_drift
from chrono.drivers.plan import DrivingPlan, LapIntention
from chrono.drivers.telemetry import DRIVER_CHANNELS, SAMPLING_S, DriverTelemetry, build_telemetry
from chrono.physics.environment import Environment
from chrono.simulation.lap import simulate_lap
from chrono.simulation.settings import SimulationSettings
from chrono.telemetry.result import LapResult
from chrono.telemetry.trace import LapContext, LapTrace, engine_context, lap_trace
from chrono.tracks.layout import DEFAULT_SECTORS, Sector, TrackLayout, track_layout
from chrono.tracks.model import LapPath, track_of
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

Kept = Literal["none", "best", "all"]
#: Quantiles of the lap times given in the statistics.
QUANTILES = (0.05, 0.25, 0.75, 0.95)
#: Time (s) between two samples of a lap meant for the analyses.
TRACE_SAMPLING_S = 0.02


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
    #: Time in each corner and straight of the layout, for a completed lap. They add up to the lap.
    zone_times_s: tuple[float, ...] = ()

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


def track_corner(plan: DrivingPlan, layout: TrackLayout | None, event: Event) -> int | None:
    """Rank of the corner of the track where an event happened, ``None`` on a straight."""
    if layout is None:
        return None
    ends = plan.mesh.closed_positions(plan.path.reference_length_m)
    corner = layout.corner_at(float(np.interp(event.distance_m, *ends)))
    return corner.number if corner else None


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
    #: Sectors and corners along the centerline, ``None`` if the path lies on an unknown track.
    layout: TrackLayout | None = None

    @property
    def session_id(self) -> str:
        """Hash of the inputs and of the versions: same inputs, same identifier."""
        own = self.layout is not None and self.layout.sectors_origin == "track"
        inputs = {
            "simulation_id": self.reference.simulation_id,
            "driver_model_version": self.driver.model_version,
            "driver": self.driver.identity(),
            "seed": self.seed,
            "laps": len(self.laps),
            "time_step_s": self.time_step_s,
            "sectors": list(self.sector_ends_m) if own else len(self.sector_ends_m),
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

    def telemetry(self, number: int, sampling_s: float = SAMPLING_S) -> DriverTelemetry:
        """Telemetry of one lap. The lap is driven again, identically."""
        if not 1 <= number <= len(self.laps):
            raise ConfigurationError(f"tour {number} absent d'une session de {len(self.laps)}")
        check_number("sampling_s", sampling_s, ge=self.time_step_s, le=1)
        drive = _drive(self.plan, self.seed, number, self.time_step_s, self.sector_ends_m, True)
        return build_telemetry(self.plan, drive, sampling_s, self._context(number))

    def trace(self, number: int, sampling_s: float = TRACE_SAMPLING_S) -> LapTrace:
        """One completed lap, ready to be compared, more finely sampled than the exports."""
        if not self.laps[number - 1].completed:
            raise ConfigurationError(f"tour {number} abandonné : aucune comparaison possible")
        label = f"{self.driver.id}, tour {number}"
        return lap_trace(self.telemetry(number, sampling_s), label)

    def _context(self, number: int) -> LapContext:
        reference = engine_context(self.reference)
        return dataclasses.replace(
            reference,
            driver_id=self.driver.id,
            kind="driver",
            lap=number,
            run_id=self.session_id,
            driver_model_version=self.driver.model_version,
            layout=self.layout,
            valid=self.laps[number - 1].valid,
        )

    def track_corner(self, event: Event) -> int | None:
        """Rank of the corner of the track where an event happened, ``None`` on a straight."""
        return track_corner(self.plan, self.layout, event)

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
        if best and self.layout is not None:
            zones = np.array([lap.zone_times_s for lap in self.valid_laps])
            result["zones"] = [
                {
                    "name": zone.name,
                    "kind": zone.kind,
                    "corner": zone.corner,
                    "best_s": float(column.min()),
                    "mean_s": float(column.mean()),
                    "std_s": float(column.std(ddof=1)) if spread else None,
                }
                for zone, column in zip(self.layout.zones(), zones.T, strict=True)
            ]
        return result

    def summary(self) -> dict[str, Any]:
        """Content of ``session.json``, without the runtime section."""
        reference = self.reference
        return {
            "format": "chrono-session",
            "version": DRIVER_SCHEMA_VERSION,
            "chrono_version": __version__,
            "physics_model_version": reference.physics_model_version,
            "driver_model_version": self.driver.model_version,
            "session_id": self.session_id,
            "reference_simulation_id": reference.simulation_id,
            "driver": self.driver.to_dict(),
            "seed": self.seed,
            "vehicle": reference.vehicle.to_dict(),
            **reference.track.describe(),
            "environment": reference.environment.to_dict(),
            "settings": dataclasses.asdict(reference.settings)
            | {"time_step_s": self.time_step_s, "sampling_s": SAMPLING_S},
            "statistics": self.statistics(),
            "telemetry": {"columns": [channel._asdict() for channel in DRIVER_CHANNELS]},
            "layout": self.layout.to_dict() if self.layout else None,
        }

    def export(self, directory: str | Path, *, telemetry: Kept = "best") -> Path:
        """Write ``session.json``, ``laps.csv``, ``zones.csv``, ``events.csv`` and some laps.

        The telemetry of the lap 7 is written in ``lap_007.csv``. If any lap is written, the one of
        the engine goes with it, in ``engine``: it is what the laps are compared with.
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
                self.track_corner(event) or "",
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
            names = ["lap", "corner", "kind", "distance_m", "value", "track_corner"]
            _write_rows(directory / "events.csv", names, events)
            if self.layout is not None:
                _write_rows(
                    directory / "zones.csv",
                    ["lap", *(zone.name for zone in self.layout.zones())],
                    [
                        [lap.number, *(f"{value:.6f}" for value in lap.zone_times_s)]
                        for lap in self.laps
                        if lap.completed
                    ],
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
        if numbers:
            self.reference.export(directory / "engine")
        return directory


def simulate_session(
    vehicle: Vehicle,
    track: LapPath,
    driver: Driver,
    laps: int = 10,
    *,
    seed: int | None = None,
    sectors: int | None = None,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
    time_step_s: float = 0.01,
) -> SessionResult:
    """Drive several flying laps. ``track`` is a track or a trajectory, as for ``simulate_lap``.

    Tyres, fuel and weather do not change. The lap ``n`` only depends on the inputs, on the seed (by
    default the one of the driver) and on ``n``: the laps are drawn independently of one another,
    except by a driver whose pace drifts (``pace_variation``). The sectors are those
    of the track. If it has none, or if ``sectors`` is given, they have equal lengths on the line.
    """
    started = time.perf_counter()
    seed = driver.seed if seed is None else seed
    check_seed("seed", seed)
    for name, value, highest in (("laps", laps, 10_000), ("sectors", sectors, 50)):
        if name == "sectors" and value is None:
            continue
        check_number(name, value, ge=1, le=highest)  # type: ignore[arg-type]
        if not isinstance(value, int):
            raise ConfigurationError(f"{name} : entier attendu, reçu {value!r}")
    check_number("time_step_s", time_step_s, gt=0, le=0.05)
    environment, settings = environment or Environment(), settings or SimulationSettings()
    reference = simulate_lap(vehicle, track, environment=environment, settings=settings)
    plan = DrivingPlan(vehicle, track, driver, environment, settings)
    ends, layout = split_lap(plan, sectors)
    timing = LapTiming(plan, layout, ends[-1])
    driven = []
    for number in range(1, laps + 1):
        drive = _drive(plan, seed, number, time_step_s, ends, False, timing.distances)
        driven.append(timing.lap(number, drive))
    result = SessionResult(
        driver=driver,
        seed=seed,
        time_step_s=time_step_s,
        reference=reference,
        laps=tuple(driven),
        sector_ends_m=ends,
        compute_time_s=time.perf_counter() - started,
        plan=plan,
        layout=layout,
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


def split_lap(
    plan: DrivingPlan, sectors: int | None
) -> tuple[tuple[float, ...], TrackLayout | None]:
    """Distances along the line of the ends of the sectors, and the layout of the lap."""
    mesh, path = plan.mesh, plan.path
    length = mesh.step_m * len(mesh.distance_m)
    along, position = mesh.closed_positions(path.reference_length_m)
    track = track_of(path)
    layout = None if track is None else track_layout(track, sectors)
    if layout is not None and layout.sectors_origin == "track":
        inner = np.interp(layout.sector_ends_m[:-1], position, along).tolist()
        return (*inner, length), layout
    count = sectors or DEFAULT_SECTORS
    ends = tuple(length * (i + 1) / count for i in range(count))
    if layout is not None:
        # Equal parts of the line, given at their positions along the centerline.
        bounds = [0.0, *np.interp(ends[:-1], along, position).tolist(), layout.length_m]
        layout = dataclasses.replace(
            layout,
            sectors=tuple(Sector(i, a, b) for i, (a, b) in enumerate(pairwise(bounds), start=1)),
        )
    return ends, layout


class LapTiming:
    """Timing lines at the ends of the corners, and the laps that result from them."""

    def __init__(self, plan: DrivingPlan, layout: TrackLayout | None, length: float) -> None:
        """``length`` is the distance at which the laps end."""
        along, position = plan.mesh.closed_positions(plan.path.reference_length_m)
        self._zones: list[list[tuple[float, float]]] = []
        for zone in layout.zones() if layout else ():
            lap_m = layout.length_m if layout else length
            self._zones.append(
                [
                    (
                        0.0 if a <= 0.0 else float(np.interp(a, position, along)),
                        length if b >= lap_m else float(np.interp(b, position, along)),
                    )
                    for a, b in zone.intervals
                ]
            )
        #: Distances to time along the line, besides the ends of the sectors.
        self.distances = tuple(
            sorted({x for zone in self._zones for pair in zone for x in pair if 0.0 < x < length})
        )

    def lap(self, number: int, drive: Drive) -> DrivenLap:
        times = drive.split_times_s
        return DrivenLap(
            number=number,
            lap_time_s=drive.lap_time_s,
            sector_times_s=drive.sector_times_s,
            events=drive.events,
            max_speed_mps=drive.max_speed_mps,
            rms_deviation_m=drive.rms_deviation_m,
            zone_times_s=()
            if drive.lap_time_s is None
            else tuple(sum(times[b] - times[a] for a, b in zone) for zone in self._zones),
        )


def lap_generator(seed: int, number: int) -> np.random.Generator:
    """Random generator of one lap. It depends on nothing else than the seed and the lap."""
    return np.random.default_rng(np.random.SeedSequence([seed, number]))


def decide_lap(
    plan: DrivingPlan, seed: int, number: int, previous: LapIntention | None = None
) -> LapIntention:
    """Decisions of the driver for one lap. They depend on the seed and on the lap only."""
    return plan.intend(lap_generator(seed, number), previous, lap_drift(plan.driver, seed, number))


def _drive(
    plan: DrivingPlan,
    seed: int,
    number: int,
    time_step_s: float,
    ends: tuple[float, ...],
    record: bool,
    splits: tuple[float, ...] = (),
) -> Drive:
    return drive_lap(
        plan,
        decide_lap(plan, seed, number),
        time_step_s=time_step_s,
        sectors=ends,
        splits=splits,
        record=record,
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
