"""Result of a race: classification, events, manoeuvres, positions, and what the traffic cost."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from chrono.analysis.session import SessionData
from chrono.core.errors import ConfigurationError, SolverError
from chrono.multicar.result import MultiCarResult
from chrono.racing.classification import Classified, RaceRules, RaceStatus, Standing
from chrono.racing.context import LapTraffic, RaceInfluences, lap_traffic
from chrono.racing.control import STATES, RaceControl, Span
from chrono.racing.events import RaceEvent, in_order
from chrono.racing.monitor import Contact
from chrono.racing.overtaking import Attempt, Outcome
from chrono.racing.settings import RaceSettings

if TYPE_CHECKING:
    from chrono.racing.race import RaceEntry, RaceSimulation


@dataclass(frozen=True, eq=False)
class RaceResult:
    """A race that has been run to its end."""

    race_id: str
    #: Everything needed to run the same race again.
    config: dict[str, Any]
    laps: int
    settings: RaceSettings
    #: From the winner to the last car, those that did not start included.
    classification: tuple[Classified, ...]
    events: tuple[RaceEvent, ...]
    #: Attempts to overtake, in the order in which they began.
    attempts: tuple[Attempt, ...]
    #: Classification at regular times.
    history: tuple[tuple[float, tuple[Standing, ...]], ...]
    #: Two cars at the same place, which should never happen.
    contacts: tuple[Contact, ...]
    #: Smallest distance (m) between two cars, the time and the cars. ``None`` for a lone car.
    closest: tuple[float, float, tuple[str, str]] | None
    #: Names of the starters, in the order of the ranks used by the attempts and the contacts.
    names: tuple[str, ...]
    reactions_s: tuple[float, ...]
    #: Race time at the end of each lap of each car.
    crossings_s: tuple[tuple[float, ...], ...]
    #: What the traffic did to each car.
    spans: tuple[tuple[Span, ...], ...]
    #: Laps and positions of the cars, as in any simulation of several cars.
    cars: MultiCarResult
    preparation_s: float
    compute_time_s: float
    _marks: tuple[tuple[Sequence[int], Sequence[int]], ...] = dataclasses.field(repr=False)
    _simulation: RaceSimulation = dataclasses.field(repr=False)

    # Classification -------------------------------------------------------------------------------

    @property
    def winner(self) -> Classified | None:
        """First car of the classification, ``None`` if nobody finished."""
        first = self.classification[0]
        return first if first.position == 1 else None

    def rank(self, name: str) -> int:
        """Rank of a car in ``names``."""
        if name not in self.names:
            raise ConfigurationError(f"voiture « {name} » absente de la course")
        return self.names.index(name)

    def lap_times_s(self, name: str) -> tuple[float, ...]:
        """Lap times of a car. The first one starts at the signal, standing start included."""
        times = self.crossings_s[self.rank(name)]
        return tuple(b - a for a, b in zip((0.0, *times), times, strict=False))

    @cached_property
    def statistics(self) -> dict[str, Any]:
        """Counts of what happened."""
        outcomes = Counter(a.outcome.value for a in self.attempts if a.outcome is not None)
        kinds = Counter(event.type.value for event in self.events)
        causes = Counter(
            event.data["cause"] for event in self.events if event.type.value == "position_change"
        )
        closest = self.closest
        return {
            "starters": len(self.names),
            "finished": sum(c.status is RaceStatus.FINISHED for c in self.classification),
            "retired": kinds["retirement"],
            "attempts": {outcome.value: outcomes[outcome.value] for outcome in Outcome},
            "lapping_attempts": sum(attempt.lapping for attempt in self.attempts),
            "position_changes": dict(sorted(causes.items())),
            "safety_braking": kinds["safety"],
            "off_track": kinds["off_track"],
            "contacts": len(self.contacts),
            "closest_m": None if closest is None else closest[0],
            "closest_s": None if closest is None else closest[1],
            "closest_cars": None if closest is None else list(closest[2]),
        }

    @cached_property
    def digest(self) -> str:
        """Hash of what the cars did: two races that share it are the same, bit for bit.

        A corner counts by its braking zone. Its number on the map only names a place: the races
        computed before the exports gave it keep the same hash.
        """
        parts = hashlib.sha256()
        for car, times in zip(self.cars.cars, self.crossings_s, strict=True):
            place = car.positions
            for values in (place.progress_m, place.lateral_offset_m, place.speed_mps, times):
                parts.update(np.asarray(values, dtype=np.float64).tobytes())
        for positions, states in self._marks:
            parts.update(np.asarray(positions, dtype=np.uint16).tobytes())
            parts.update(np.asarray(states, dtype=np.uint8).tobytes())
        events = [event.to_dict(rank) for rank, event in enumerate(self.events, start=1)]
        for event in events:
            zone = event["data"].get("braking_zone")
            if zone is not None:
                known = {k: v for k, v in event["data"].items() if k != "braking_zone"}
                event["data"] = known | {"corner": zone}
        parts.update(json.dumps(events, sort_keys=True).encode())
        return parts.hexdigest()[:16]

    # Positions ------------------------------------------------------------------------------------

    def positions(self, name: str) -> dict[str, Any]:
        """Channels of the positions of one car, with its place in the race and its state."""
        rank = self.rank(name)
        place = self.cars.cars[rank].positions
        marks, states = self._marks[rank]
        channels = {field.name: getattr(place, field.name) for field in dataclasses.fields(place)}
        labels = np.array(STATES)[np.asarray(states, dtype=np.intp)]
        return channels | {"position": np.asarray(marks, dtype=np.intp), "state": labels}

    # Analyses -------------------------------------------------------------------------------------

    def traffic(self, name: str) -> tuple[LapTraffic, ...]:
        """What the other cars did to each lap of a car."""
        rank = self.rank(name)
        return lap_traffic(
            self.spans[rank],
            self.crossings_s[rank],
            [attempt for attempt in self.attempts if attempt.attacker == rank],
            [attempt for attempt in self.attempts if attempt.target == rank],
            self.cars.track.length_m,
        )

    def alone(self, name: str) -> RaceResult:
        """The same car alone: same slot, same start, same draws, nobody else on the track.

        The difference of the lap times is what the others cost, or brought through their wake.
        """
        return self._simulation.alone(self.names[self.rank(name)]).run()

    def session(self, name: str) -> SessionData:
        """Flying laps of one car, for the analyses, the diagnostics and the engineer.

        The first lap is left out: it starts from rest. The influence of the other cars goes with
        the laps, so that the diagnostics do not take it for a mistake of the driver. Without the
        telemetry of the race, only the lap times and the errors are there.
        """
        data = self.cars.session(self.names[self.rank(name)])
        laps = data.laps[1:]
        if not any(lap.completed for lap in laps):
            raise ConfigurationError(f"voiture « {name} » : aucun tour lancé")
        influences = RaceInfluences({lap.lap: lap for lap in self.traffic(name)})
        return dataclasses.replace(data, laps=laps, influences=influences)

    # Export ---------------------------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """Content of ``race_result.json``, without the runtime section."""
        from chrono.racing.export import describe_race

        return describe_race(self)

    def export(self, directory: str | Path, *, positions: str = "csv") -> Path:
        """Write the race in a directory. See :mod:`chrono.racing.export` for the files.

        ``positions`` is ``csv``, ``csv.gz`` (compressed), ``npz`` (binary) or ``none``.
        """
        from chrono.racing.export import export_race

        return export_race(self, Path(directory), positions)


def build_result(
    simulation: RaceSimulation,
    control: RaceControl,
    cars: MultiCarResult,
    preparation_s: float,
    compute_time_s: float,
) -> RaceResult:
    """Gather what the race left, and check that it is consistent."""
    names = tuple(entrant.id for entrant in control.entrants)
    closest = control.monitor.closest
    result = RaceResult(
        race_id=control.race_id,
        config=simulation.to_dict(),
        laps=control.laps,
        settings=control.settings,
        classification=classify(simulation.entries, control),
        events=in_order(control.events),
        attempts=tuple(control.tactics.attempts),
        history=tuple(control.history),
        contacts=tuple(control.monitor.contacts),
        closest=None
        if closest is None
        else (closest[0], closest[1], (names[closest[2][0]], names[closest[2][1]])),
        names=names,
        reactions_s=tuple(control.reactions_s),
        crossings_s=tuple(tuple(times) for times in control.crossings_s),
        spans=tuple(tuple(sorted(spans, key=lambda s: s.started_s)) for spans in control.spans),
        cars=cars,
        preparation_s=preparation_s,
        compute_time_s=compute_time_s,
        _marks=tuple(control.marks),
        _simulation=simulation,
    )
    _check(result)
    return result


def classify(entries: Sequence[RaceEntry], control: RaceControl) -> tuple[Classified, ...]:
    """Final classification.

    The cars that took the flag come first, by laps then by time, then those that retired, by
    distance, then those that did not start. Only the classified ones have a position.
    """
    rules: RaceRules = control.settings.rules
    ranks = range(len(control.entrants))
    best = max((control.laps_done[k] for k in control.over_s), default=0)
    needed = rules.classified_share * best

    def key(k: int) -> tuple[bool, float, float]:
        over = k in control.over_s
        if over:
            return (False, -control.laps_done[k], control.over_s[k])
        return (True, -control.progress_m(k), 0.0)

    ordered = sorted(ranks, key=key)
    winner = ordered[0] if ordered and ordered[0] in control.over_s else None
    lines: list[Classified] = []
    for k in ordered:
        laps, entrant = control.laps_done[k], control.entrants[k]
        enough = winner is not None and laps >= needed
        if k in control.over_s:
            status = RaceStatus.FINISHED if enough else RaceStatus.NOT_CLASSIFIED
        else:
            status = RaceStatus.CLASSIFIED if enough and laps else RaceStatus.RETIRED
        times = control.crossings_s[k]
        lap_times = [b - a for a, b in zip([0.0, *times], times, strict=False)]
        total = control.over_s.get(k)
        same = winner is not None and total is not None and laps == control.laps_done[winner]
        attempts = [a for a in control.tactics.attempts if a.attacker == k]
        passes = [a for a in attempts if a.outcome is Outcome.SUCCESS]
        fastest = min(lap_times, default=None)
        lines.append(
            Classified(
                position=len(lines) + 1
                if status in (RaceStatus.FINISHED, RaceStatus.CLASSIFIED)
                else None,
                car=entrant.id,
                number=entrant.number,
                driver=entrant.driver.id,
                vehicle=entrant.vehicle.id,
                grid=entrant.slot.position,
                status=status,
                laps=laps,
                total_time_s=total,
                gap_s=total - control.over_s[winner]
                if same and total is not None and winner is not None
                else None,
                laps_down=max(0, best - laps),
                best_lap_s=fastest,
                best_lap=None if fastest is None else lap_times.index(fastest) + 1,
                overtakes=sum(not attempt.lapping for attempt in passes),
                lapped_cars_passed=sum(attempt.lapping for attempt in passes),
                attempts=len(attempts),
            )
        )
    # The classified cars come before the others, whatever the distance of those.
    lines.sort(key=lambda line: line.position is None)
    lines = [
        dataclasses.replace(line, position=None if line.position is None else rank)
        for rank, line in enumerate(lines, start=1)
    ]
    absent = sorted((e for e in entries if not e.starts), key=lambda entry: entry.number)
    for entry in absent:
        lines.append(
            Classified(
                position=None,
                car=entry.id,
                number=entry.number,
                driver=entry.driver.id,
                vehicle=entry.vehicle.id,
                grid=None,
                status=RaceStatus.NOT_STARTED,
                laps=0,
                total_time_s=None,
                gap_s=None,
                laps_down=best,
                best_lap_s=None,
                best_lap=None,
                overtakes=0,
                lapped_cars_passed=0,
                attempts=0,
            )
        )
    return tuple(lines)


def _check(result: RaceResult) -> None:
    """Compare the records of the race, written by different parts of it. Any gap is a defect."""
    for rank, car in enumerate(result.cars.cars):
        times = result.crossings_s[rank]
        ends = [
            start + lap.lap_time_s
            for start, lap in zip(car.lap_starts_s, car.laps, strict=True)
            if lap.lap_time_s is not None
        ]
        if len(ends) != len(times) or not np.allclose(ends, times, rtol=0.0, atol=1e-9):
            raise SolverError(f"{car.id} : temps de passage incohérents")
        if len(car.positions.time_s) != len(result._marks[rank][0]):
            raise SolverError(
                f"{car.id} : positions et états enregistrés à des instants différents"
            )
    finished = [line for line in result.classification if line.total_time_s is not None]
    keys = [(-line.laps, line.total_time_s) for line in finished]
    if keys != sorted(keys):
        raise SolverError("classement final incohérent avec les temps d'arrivée")
