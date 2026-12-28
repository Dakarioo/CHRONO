"""A race: the cars entered, the grid, and the simulation."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import time
from collections.abc import Collection
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import numpy as np

from chrono._version import DRIVER_MODEL_VERSION, PHYSICS_MODEL_VERSION, RACE_MODEL_VERSION
from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError, SolverError
from chrono.drivers.loader import load_driver
from chrono.drivers.model import Driver, check_seed
from chrono.multicar.simulation import CarEntry, MultiCarSimulation
from chrono.physics.environment import Environment
from chrono.racing.control import Entrant, RaceControl
from chrono.racing.grid import GridSlot, build_grid
from chrono.racing.lines import PathGeometry, RaceLines
from chrono.racing.results import RaceResult, build_result
from chrono.racing.settings import RaceSettings
from chrono.simulation.settings import SimulationSettings
from chrono.tracks.loader import load_track
from chrono.tracks.model import Track, without_labels
from chrono.vehicles.loader import load_vehicle
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

_MOST_LAPS = 200
#: Added to the seed of the race: the one of each car comes from its number.
_STREAM = 0xCA45
#: Fields of a track that only name it.
_TRACK_NAMES = ("id", "name", "description")
#: Mean speed (m/s) under which a race is stopped: the cars no longer make progress.
_SLOWEST_MPS = 3.0


@dataclass(frozen=True, slots=True)
class RaceEntry:
    """What the user enters: a car, its driver and its number."""

    vehicle: Vehicle
    driver: Driver
    number: int
    #: Start position, from 1. Without it, the order of the entries.
    grid: int | None = None
    #: ``False`` for a car that is entered but does not take the start.
    starts: bool = True
    #: Distance, in laps, after which the car gives up: to write a scenario, never drawn.
    retires_after: float | None = None

    @property
    def id(self) -> str:
        return f"car{self.number:02d}"

    def to_dict(self) -> dict[str, Any]:
        """Entry of a race file, with the whole car and the whole driver."""
        data: dict[str, Any] = {
            "number": self.number,
            "car": self.vehicle.to_dict(),
            "driver": self.driver.to_dict(),
        }
        if self.grid is not None:
            data["grid"] = self.grid
        if not self.starts:
            data["starts"] = False
        if self.retires_after is not None:
            data["retires_after"] = self.retires_after
        return data


class RaceSimulation:
    """A race on the axis of a track, from the grid to the flag.

    The same track, entries, settings and seed give the same race, bit for bit, whatever the order
    in which the cars are entered as long as their start positions are given.
    """

    def __init__(
        self,
        track: Track | str,
        laps: int,
        seed: int = 0,
        *,
        settings: RaceSettings | None = None,
        environment: Environment | None = None,
        simulation: SimulationSettings | None = None,
        telemetry: bool = False,
        name: str = "",
    ) -> None:
        """``telemetry`` keeps every time step of every lap, for the diagnostics of the engineer: it
        takes most of the memory of a long race.
        """
        self.name = name
        self.track = load_track(track) if isinstance(track, str) else track
        if not isinstance(self.track, Track):
            raise ConfigurationError("course : un circuit est attendu, pas une trajectoire")
        check_number("laps", laps, ge=1, le=_MOST_LAPS)
        if not isinstance(laps, int):
            raise ConfigurationError(f"laps : entier attendu, reçu {laps!r}")
        check_seed("seed", seed)
        self.laps, self.seed = laps, seed
        self.settings = settings or RaceSettings()
        self.environment = environment or Environment()
        self.simulation = simulation or SimulationSettings()
        self.telemetry = telemetry
        self._entries: list[RaceEntry] = []

    @property
    def entries(self) -> tuple[RaceEntry, ...]:
        return tuple(self._entries)

    def add_entry(
        self,
        car: Vehicle | str,
        driver: Driver | str,
        number: int,
        *,
        grid: int | None = None,
        starts: bool = True,
        retires_after: float | None = None,
    ) -> RaceEntry:
        """Enter a car. ``car`` and ``driver`` are objects, identifiers or files."""
        vehicle = load_vehicle(car) if isinstance(car, str) else car
        pilot = load_driver(driver) if isinstance(driver, str) else driver
        check_number("number", number, ge=0, le=999)
        if not isinstance(number, int):
            raise ConfigurationError(f"number : entier attendu, reçu {number!r}")
        if any(entry.number == number for entry in self._entries):
            raise ConfigurationError(f"course : deux voitures portent le numéro {number}")
        if vehicle.body is None:
            raise ConfigurationError(
                f"{vehicle.id} : une course demande les dimensions de la voiture (section « body »)"
            )
        if grid is not None:
            check_number("grid", grid, ge=1, le=999)
        if retires_after is not None:
            check_number("retires_after", retires_after, gt=0, le=self.laps)
        entry = RaceEntry(vehicle, pilot, number, grid, starts, retires_after)
        self._entries.append(entry)
        self.__dict__.pop("_slots", None)
        return entry

    def car_seed(self, number: int) -> int:
        """Seed of the draws of one car: from the seed of the race and the number of the car."""
        sequence = np.random.SeedSequence([self.seed, number, _STREAM])
        return int(sequence.generate_state(1)[0])

    def starters(self) -> list[RaceEntry]:
        """Cars on the grid, from the first position to the last."""
        starters = [entry for entry in self._entries if entry.starts]
        if not starters:
            raise ConfigurationError("course : aucune voiture au départ")
        given = [entry.grid for entry in starters]
        if all(place is None for place in given):
            return starters
        if any(place is None for place in given):
            raise ConfigurationError(
                "course : donnez la position de départ de toutes les voitures, ou d'aucune"
            )
        if len(set(given)) < len(given):
            raise ConfigurationError("course : deux voitures à la même position de départ")
        return sorted(starters, key=lambda entry: entry.grid or 0)

    def grid(self) -> tuple[GridSlot, ...]:
        """Places of the starters, from the first to the last."""
        return self._slots

    @cached_property
    def _geometry(self) -> PathGeometry:
        return PathGeometry(self.track, self.simulation.step_m)

    @cached_property
    def _slots(self) -> tuple[GridSlot, ...]:
        bodies = [entry.vehicle.body for entry in self.starters() if entry.vehicle.body]
        return build_grid(self._geometry, bodies, self.settings.grid)

    def to_dict(self) -> dict[str, Any]:
        """Race file that holds everything: track, cars and drivers included."""
        data: dict[str, Any] = {
            "track": dict(self.track.source),
            "laps": self.laps,
            "seed": self.seed,
            "environment": self.environment.to_dict(),
            "simulation": dataclasses.asdict(self.simulation),
            "settings": self.settings.to_dict(),
            "entries": [entry.to_dict() for entry in self._entries],
        }
        return {"name": self.name} | data if self.name else data

    @property
    def race_id(self) -> str:
        """Hash of everything that may change the race. The order of the entries is not part of it,
        the names of the cars, of the drivers and of the track neither.
        """
        slots = dict(zip((entry.number for entry in self.starters()), self.grid(), strict=True))
        cars = [
            {
                "number": entry.number,
                "vehicle": entry.vehicle.identity(),
                "body": entry.vehicle.body and dataclasses.asdict(entry.vehicle.body),
                "driver": entry.driver.identity(),
                "craft": dataclasses.asdict(entry.driver.craft),
                "seed": self.car_seed(entry.number),
                "slot": slots[entry.number].to_dict() if entry.starts else None,
                "retires_after": entry.retires_after,
            }
            for entry in sorted(self._entries, key=lambda entry: entry.number)
        ]
        shape = {
            key: value
            for key, value in without_labels(self.track.source).items()
            if key not in _TRACK_NAMES
        }
        inputs = {
            "race_model_version": RACE_MODEL_VERSION,
            "physics_model_version": PHYSICS_MODEL_VERSION,
            "driver_model_version": DRIVER_MODEL_VERSION,
            "track": shape or {"id": self.track.id},
            "laps": self.laps,
            "environment": self.environment.to_dict(),
            "simulation": dataclasses.asdict(self.simulation),
            "settings": self.settings.to_dict(),
            "cars": cars,
        }
        text = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def alone(self, name: str) -> RaceSimulation:
        """The same race with one car only, on its slot and with the same draws."""
        return self.subset([name])

    def subset(self, names: Collection[str]) -> RaceSimulation:
        """The same race without some of its cars. Those that stay keep their slots and draws."""
        known = {entry.id: entry for entry in self.starters()}
        for name in names:
            if name not in known:
                raise ConfigurationError(f"voiture « {name} » absente de la course")
        kept = [name in names for name in known]
        race = RaceSimulation(
            self.track,
            self.laps,
            self.seed,
            settings=self.settings,
            environment=self.environment,
            simulation=self.simulation,
            telemetry=self.telemetry,
            name=self.name,
        )
        race._entries = [entry for entry in known.values() if entry.id in names]
        slots = zip(self.grid(), kept, strict=True)
        race.__dict__["_slots"] = tuple(slot for slot, stays in slots if stays)
        return race

    def prepare(self) -> tuple[MultiCarSimulation, RaceControl]:
        """Build the simulation, ready to be moved step by step."""
        starters, settings, geometry = self.starters(), self.settings, self._geometry
        bodies = [entry.vehicle.body for entry in starters if entry.vehicle.body]
        slots = self.grid()
        columns = sorted({slot.lateral_m for slot in slots})
        lines = RaceLines(geometry, max(body.width_m for body in bodies), columns)
        entrants = [
            Entrant(
                id=entry.id,
                number=entry.number,
                vehicle=entry.vehicle,
                body=body,
                driver=entry.driver,
                seed=self.car_seed(entry.number),
                slot=slot,
                retires_after=entry.retires_after,
            )
            for entry, body, slot in zip(starters, bodies, slots, strict=True)
        ]
        # By number: nothing depends on the order of the entries, not even the ties.
        entrants.sort(key=lambda entrant: entrant.number)
        control = RaceControl(entrants, lines, self.laps, settings, self.race_id)
        simulation = MultiCarSimulation(
            [
                CarEntry(item.vehicle, self.track, item.driver, id=item.id, seed=item.seed)
                for item in entrants
            ],
            laps=self.laps,
            interactions=control,
            environment=self.environment,
            settings=self.simulation,
            time_step_s=settings.time_step_s,
            sampling_s=settings.sampling_s,
            telemetry=self.telemetry,
        )
        return simulation, control

    def run(self) -> RaceResult:
        """Run the race to its end."""
        started = time.perf_counter()
        simulation, control = self.prepare()
        prepared = time.perf_counter()
        longest = (self.laps + 1) * self.track.length_m / _SLOWEST_MPS
        while simulation.running:
            simulation.step()
            if simulation.clock_s > longest:
                raise SolverError(
                    f"course arrêtée après {longest:.0f} s : les voitures n'avancent plus"
                )
        done = time.perf_counter()
        simulation.compute_time_s = done - prepared
        result = build_result(
            self, control, simulation.result(), prepared - started, done - prepared
        )
        logger.info(
            "course de %d voitures, %d tours de %s : %.0f s simulées en %.1f s",
            len(control.cars),
            self.laps,
            self.track.id,
            simulation.clock_s,
            result.compute_time_s,
        )
        return result
