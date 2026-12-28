"""Cars that share a clock.

Every car keeps its own state, its own driver and its own random draws
(:class:`~chrono.drivers.car.DrivenCar`). The simulation moves all of them by the same time step,
in the order of the entries. Nothing passes from one car to another: a car drives exactly the laps
that it would drive alone, bit for bit. The interactions of the phase 04 will take place between two
steps, where the state of every car is known at the same instant.

A car starts at the last corner before the line, at the speed of its driver, once its start delay
has passed. It is not the start of a race: there is no grid yet.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from chrono.core.checks import check_identifier, check_number
from chrono.core.errors import ConfigurationError
from chrono.drivers.car import CarStatus, DrivenCar
from chrono.drivers.model import Driver, check_seed
from chrono.drivers.plan import DrivingPlan, LapIntention
from chrono.drivers.session import LapTiming, decide_lap, split_lap
from chrono.multicar.frame import TrackFrame
from chrono.multicar.result import CarResult, MultiCarResult, Positions
from chrono.physics.environment import Environment
from chrono.simulation.settings import SimulationSettings
from chrono.telemetry.trace import vehicle_key
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import LapPath, Track, track_of, without_labels
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

SAMPLING_S = 0.1
_MOST_LAPS = 1000
_Sample = tuple[int, int, float, float, float, float, float]


@dataclass(frozen=True, slots=True)
class CarEntry:
    """One car of the simulation: vehicle, line, driver and random draws."""

    vehicle: Vehicle
    #: Track, or trajectory on this track.
    path: LapPath
    driver: Driver
    #: Name of the car in the results, by default the identifier of the driver.
    id: str | None = None
    #: By default, the seed of the driver.
    seed: int | None = None
    #: Time (s) on the common clock when the car starts: a whole number of time steps.
    start_delay_s: float = 0.0


@dataclass(frozen=True, slots=True)
class CarState:
    """State of one car at one instant of the common clock."""

    car: str
    #: ``None`` while the car waits for its start.
    status: CarStatus | None
    time_s: float
    #: Lap in progress, from 1. The run-up to the line belongs to the first one.
    lap: int
    x_m: float
    y_m: float
    #: Position along the centerline of the track, common to all the cars.
    track_distance_m: float
    #: Distance to the centerline, positive on the left.
    lateral_offset_m: float
    #: Position along the centerline since the start line of the first lap, over all the laps.
    progress_m: float
    #: Distance really driven since the start of the car.
    driven_m: float
    speed_mps: float
    acceleration_mps2: float
    #: Whether the tyres cannot give the lateral force that the driver wants.
    sliding: bool
    #: Whether the lap in progress still counts.
    valid: bool


class _Seat:
    """A car in the simulation, with what is needed to place and time it."""

    def __init__(
        self,
        name: str,
        entry: CarEntry,
        plan: DrivingPlan,
        frame: TrackFrame,
        start: int,
        laps: int,
        time_step_s: float,
        sectors: int | None,
        record: bool,
    ) -> None:
        self.name, self.entry, self.plan, self.frame, self.start = name, entry, plan, frame, start
        self.seed = entry.driver.seed if entry.seed is None else entry.seed
        self.ends, self.layout = split_lap(plan, sectors)
        self.timing = LapTiming(plan, self.layout, self.ends[-1])
        self.samples: list[_Sample] = []

        def renew(lap: int, previous: LapIntention) -> LapIntention:
            return decide_lap(plan, self.seed, lap, previous)

        self.car = DrivenCar(
            plan,
            decide_lap(plan, self.seed, 1),
            time_step_s=time_step_s,
            sectors=self.ends,
            splits=self.timing.distances,
            record=record,
            laps=laps,
            renew=renew,
        )
        mesh = plan.mesh
        length = mesh.step_m * len(mesh.distance_m)
        turn = 2 * np.pi * round(float(mesh.heading_rad[-1] - mesh.heading_rad[0]) / (2 * np.pi))
        self._along, self._position = mesh.closed_positions(plan.path.reference_length_m)
        self._line = tuple(
            np.append(values, values[0] + extra)
            for values, extra in ((mesh.x_m, 0.0), (mesh.y_m, 0.0), (mesh.heading_rad, turn))
        )
        self._length = length

    def sample(self, step: int) -> None:
        car = self.car
        self.samples.append(
            (
                step,
                car.lap,
                car.path_position_m,
                car.deviation,
                car.speed,
                car.acceleration,
                car.driven_m,
            )
        )

    def place(
        self, along: FloatArray, deviation: FloatArray
    ) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
        """X, Y, progress along the centerline and distance to it, from the state on the line."""
        laps, rest = np.divmod(along, self._length)
        x, y, heading = (np.interp(rest, self._along, values) for values in self._line)
        x, y = x - deviation * np.sin(heading), y + deviation * np.cos(heading)
        near = laps * self.frame.length_m + np.interp(rest, self._along, self._position)
        progress, lateral = self.frame.locate(x, y, near)
        return x, y, progress, lateral


class MultiCarSimulation:
    """Several cars on one track, moved together by a common clock."""

    def __init__(
        self,
        entries: Sequence[CarEntry],
        *,
        laps: int = 1,
        interactions: bool = False,
        environment: Environment | None = None,
        settings: SimulationSettings | None = None,
        time_step_s: float = 0.01,
        sampling_s: float = SAMPLING_S,
        sectors: int | None = None,
        telemetry: bool = False,
    ) -> None:
        """``sampling_s`` separates two recorded positions. With ``telemetry``, every time step of
        every lap is kept too, for the analyses.
        """
        if interactions:
            raise ConfigurationError(
                "interactions entre voitures : pas encore disponibles, chaque voiture roule seule"
            )
        if not entries:
            raise ConfigurationError("simulation à plusieurs voitures : au moins une voiture")
        check_number("laps", laps, ge=1, le=_MOST_LAPS)
        check_number("time_step_s", time_step_s, gt=0, le=0.05)
        if not isinstance(laps, int):
            raise ConfigurationError(f"laps : entier attendu, reçu {laps!r}")
        self.laps, self.time_step_s, self.telemetry = laps, time_step_s, telemetry
        self.environment = environment or Environment()
        self.settings = settings or SimulationSettings()
        self._every = _steps("sampling_s", sampling_s, time_step_s)
        if self._every < 1:
            raise ConfigurationError("sampling_s : au moins un pas de temps attendu")
        self.sampling_s = self._every * time_step_s
        self.track = _common_track(entries)
        self.frame = TrackFrame(self.track)
        #: Steps done by the common clock.
        self.steps = 0
        self.compute_time_s = 0.0

        # A plan is the slowest part to prepare: two identical cars share it, even loaded twice.
        plans: dict[tuple[str, int, Driver], DrivingPlan] = {}
        self._seats = []
        for name, entry in zip(_names(entries), entries, strict=True):
            check_seed("seed", entry.driver.seed if entry.seed is None else entry.seed)
            key = (vehicle_key(entry.vehicle.to_dict()), id(entry.path), entry.driver)
            if key not in plans:
                plans[key] = DrivingPlan(
                    entry.vehicle, entry.path, entry.driver, self.environment, self.settings
                )
            start = _steps("start_delay_s", entry.start_delay_s, time_step_s)
            self._seats.append(
                _Seat(
                    name,
                    entry,
                    plans[key],
                    self.frame,
                    start,
                    laps,
                    time_step_s,
                    sectors,
                    telemetry,
                )
            )
        self._active = list(self._seats)

    @property
    def clock_s(self) -> float:
        """Common clock: zero when the first cars start."""
        return self.steps * self.time_step_s

    @property
    def running(self) -> bool:
        """Whether some cars have laps left, those that wait for their start included."""
        return bool(self._active)

    def step(self) -> None:
        """Move every car by one time step."""
        now, sampled = self.steps, self.steps % self._every == 0
        ended = False
        for seat in self._active:
            if now < seat.start:
                continue
            if sampled:
                seat.sample(now)
            seat.car.step()
            if seat.car.status is not CarStatus.RUNNING:
                seat.sample(now + 1)
                ended = True
        self.steps += 1
        if ended:
            self._active = [s for s in self._active if s.car.status is CarStatus.RUNNING]

    def run(self, until_s: float | None = None) -> MultiCarResult:
        """Move the cars until they have finished, or until a time of the common clock.

        A simulation stopped early can go on: calling ``run`` again continues where it was.
        """
        started = time.perf_counter()
        last = None if until_s is None else _steps("until_s", until_s, self.time_step_s)
        while self._active and (last is None or self.steps < last):
            self.step()
        self.compute_time_s += time.perf_counter() - started
        logger.info(
            "%d voitures sur %s : %.1f s simulées en %.2f s",
            len(self._seats),
            self.track.id,
            self.clock_s,
            self.compute_time_s,
        )
        return self.result()

    def states(self) -> tuple[CarState, ...]:
        """State of every car now, in the order of the entries."""
        result = []
        for seat in self._seats:
            car = seat.car
            along = np.array([car.path_position_m])
            x, y, progress, lateral = seat.place(along, np.array([car.deviation]))
            waiting = self.steps <= seat.start and car.clock == 0.0
            result.append(
                CarState(
                    car=seat.name,
                    status=None if waiting else car.status,
                    time_s=self.clock_s,
                    lap=car.lap,
                    x_m=float(x[0]),
                    y_m=float(y[0]),
                    track_distance_m=float(progress[0]) % self.track.length_m,
                    lateral_offset_m=float(lateral[0]),
                    progress_m=float(progress[0]),
                    driven_m=car.driven_m,
                    speed_mps=car.speed,
                    acceleration_mps2=car.acceleration,
                    sliding=car.lacking,
                    valid=car.on_track,
                )
            )
        return tuple(result)

    def result(self) -> MultiCarResult:
        """What happened so far. The laps in progress are not among the laps."""
        return MultiCarResult(
            track=self.track,
            laps=self.laps,
            clock_s=self.clock_s,
            time_step_s=self.time_step_s,
            sampling_s=self.sampling_s,
            environment=self.environment,
            settings=self.settings,
            cars=tuple(self._car(seat) for seat in self._seats),
            compute_time_s=self.compute_time_s,
        )

    def _car(self, seat: _Seat) -> CarResult:
        car, delay = seat.car, seat.start * self.time_step_s
        samples = list(seat.samples)
        if car.status is CarStatus.RUNNING and self.steps > seat.start:
            seat.sample(self.steps)
            samples.append(seat.samples.pop())
        table = np.array(samples, dtype=np.float64).reshape(-1, 7)
        x, y, progress, lateral = seat.place(table[:, 2], table[:, 3])
        entry = seat.entry
        return CarResult(
            id=seat.name,
            run_id=self._run_id(seat),
            vehicle=entry.vehicle,
            path=entry.path,
            driver=entry.driver,
            seed=seat.seed,
            start_delay_s=delay,
            status=car.status,
            laps=tuple(seat.timing.lap(n, drive) for n, drive in enumerate(car.drives, start=1)),
            lap_starts_s=tuple(delay + drive.started_s for drive in car.drives),
            drives=tuple(car.drives) if self.telemetry else (),
            positions=Positions(
                time_s=table[:, 0] * self.time_step_s,
                lap=table[:, 1].astype(np.intp),
                x_m=x,
                y_m=y,
                track_distance_m=np.mod(progress, self.track.length_m),
                lateral_offset_m=lateral,
                progress_m=progress,
                driven_m=table[:, 6],
                speed_mps=table[:, 4],
                acceleration_mps2=table[:, 5],
            ),
            plan=seat.plan,
            layout=seat.layout,
            sector_ends_m=seat.ends,
        )

    def _run_id(self, seat: _Seat) -> str:
        """Hash of the inputs of one car. The other cars are not part of it: they change nothing."""
        entry = seat.entry
        inputs = {
            # Until the version 0.3, the line of the driver jumped sideways between two laps. The
            # results differ, so must their identifiers.
            "mode": "successive laps" if self.laps < 2 else "successive laps, continuous line",
            "physics_model_version": seat.plan.dynamics.model_version,
            "driver_model_version": entry.driver.model_version,
            "vehicle": vehicle_key(entry.vehicle.to_dict()),
            "path": without_labels(entry.path.source) or {"id": entry.path.id},
            "driver": entry.driver.identity(),
            "seed": seat.seed,
            "laps": self.laps,
            "time_step_s": self.time_step_s,
            "environment": self.environment.to_dict(),
            "settings": dataclasses.asdict(self.settings),
            "sectors": list(seat.ends),
        }
        text = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()[:16]


def simulate_together(
    entries: Sequence[CarEntry], laps: int = 1, *, until_s: float | None = None, **options: object
) -> MultiCarResult:
    """Drive several cars at the same time. ``options`` are those of :class:`MultiCarSimulation`."""
    return MultiCarSimulation(entries, laps=laps, **options).run(until_s)  # type: ignore[arg-type]


def _steps(name: str, duration_s: float, time_step_s: float) -> int:
    """Whole number of time steps in a duration."""
    check_number(name, duration_s, ge=0)
    count = round(duration_s / time_step_s)
    if abs(duration_s - count * time_step_s) > 1e-6 * time_step_s:
        raise ConfigurationError(
            f"{name} : nombre entier de pas de {time_step_s} s attendu, reçu {duration_s}"
        )
    return count


def _names(entries: Sequence[CarEntry]) -> list[str]:
    """Names of the cars. Those given must differ; the others are numbered if needed."""
    given = [entry.id for entry in entries if entry.id is not None]
    for name in given:
        check_identifier("id", name)
    if len(set(given)) < len(given):
        raise ConfigurationError("simulation à plusieurs voitures : identifiants en double")
    taken, names = set(given), []
    for entry in entries:
        name, rank = entry.id or entry.driver.id, 2
        while entry.id is None and name in taken:
            name, rank = f"{entry.driver.id}_{rank}", rank + 1
        taken.add(name)
        names.append(name)
    return names


def _common_track(entries: Sequence[CarEntry]) -> Track:
    """The track on which all the lines lie."""
    tracks = [track_of(entry.path) for entry in entries]
    first = tracks[0]
    if first is None or any(track is None for track in tracks):
        raise ConfigurationError("trajectoire sans circuit : aucun repère commun aux voitures")
    if any(
        track is not None and without_labels(track.source) != without_labels(first.source)
        for track in tracks
    ):
        names = ", ".join(dict.fromkeys(track.id for track in tracks if track))
        raise ConfigurationError(f"voitures sur des circuits différents : {names}")
    return first
