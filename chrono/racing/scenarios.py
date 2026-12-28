"""Validation scenarios of the races: each one runs a race and checks what must be true of it.

The bundled races hold the scenarios. A scenario fails if a single one of its checks does: nothing
is averaged, and no expected result is adjusted afterwards.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from chrono.core.errors import ConfigurationError
from chrono.drivers.car import DrivenCar
from chrono.drivers.loader import load_driver
from chrono.drivers.plan import DrivingPlan
from chrono.multicar.simulation import CarEntry, MultiCarSimulation
from chrono.racing.car import RacePace, RacingCar
from chrono.racing.classification import RaceStatus
from chrono.racing.config import load_race
from chrono.racing.events import EventType
from chrono.racing.grid import GridSettings
from chrono.racing.lines import PathGeometry, RaceLines
from chrono.racing.overtaking import Outcome
from chrono.racing.race import RaceSimulation
from chrono.racing.results import RaceResult
from chrono.racing.settings import RaceSettings
from chrono.simulation.settings import SimulationSettings
from chrono.simulation.speed_profile import solve_open_profile
from chrono.tracks.loader import load_track, track_from_dict
from chrono.validation.analytic import AIR_DENSITY, DRAG_AREA, MASS, POWER_W, reference_vehicle
from chrono.vehicles.loader import load_vehicle

#: Largest delay (share of the time) of a perfect driver on the best possible standing start. The
#: engine profile starts at full force at once; the pedals of a driver do not.
START_TOLERANCE = 0.02


@dataclass(frozen=True, slots=True)
class ScenarioCheck:
    """One property of one scenario."""

    scenario: str
    name: str
    passed: bool
    detail: str


def run_scenarios(names: Sequence[str] = ()) -> list[ScenarioCheck]:
    """Run the scenarios, all of them by default."""
    unknown = sorted(set(names) - set(SCENARIOS))
    if unknown:
        raise ConfigurationError(
            f"scénario inconnu : {', '.join(unknown)} ; disponibles : {', '.join(SCENARIOS)}"
        )
    checks = []
    for name in names or SCENARIOS:
        found = SCENARIOS[name]()
        checks += [ScenarioCheck(name, *check) for check in found]
    return checks


_Checks = list[tuple[str, bool, str]]


def _common(result: RaceResult) -> _Checks:
    """What every race must respect."""
    left = [line for line in result.classification if line.status is RaceStatus.RUNNING]
    closest = result.closest
    return [
        (
            "aucun contact",
            not result.contacts,
            f"{len(result.contacts)} contact(s), {closest[0]:.2f} m au plus près"
            if closest
            else "une seule voiture",
        ),
        ("toutes les voitures arrêtées", not left, f"{len(result.names)} voitures au départ"),
        ("ordre cohérent", _ordered(result), "tours, temps d'arrivée et classement comparés"),
        (
            "journal fidèle",
            _told(result),
            f"{len(result.events)} événements rejoués depuis la grille",
        ),
        _forces(result),
        _outings(result),
    ]


def _ordered(result: RaceResult) -> bool:
    """Whether the last provisional order is the one of the final classification."""
    last = [line.car for line in result.history[-1][1] if line.status is RaceStatus.FINISHED]
    final = [line.car for line in result.classification if line.total_time_s is not None]
    return last == final


def _told(result: RaceResult) -> bool:
    """Play the events again, alone: they must lead to the same order, laps and outcomes."""
    order: list[str] = []
    laps = dict.fromkeys(result.names, 0)
    outcomes: dict[int, str] = {}
    clock = 0.0
    for event in result.events:
        kind, data = event.type, event.data
        if event.time_s < clock:
            return False
        clock = event.time_s
        if kind is EventType.GRID:
            order = list(event.cars)
        elif kind is EventType.POSITION_CHANGE:
            place = order.index(event.cars[0])
            if place == 0 or order[place - 1] != event.cars[1] or data["to"] > place:
                return False
            order[place - 1 : place + 1] = [event.cars[0], event.cars[1]]
        elif kind is EventType.LINE_CROSSING:
            laps[event.cars[0]] += 1
            if data["laps"] != laps[event.cars[0]]:
                return False
        elif kind in (EventType.OVERTAKE, EventType.OVERTAKE_FAILED):
            outcomes[data["attempt"]] = data["outcome"]
    known = {a.id: a.outcome.value for a in result.attempts if a.outcome is not None}
    return (
        order == [line.car for line in result.history[-1][1]]
        and all(laps[line.car] == line.laps for line in result.classification if line.car in laps)
        and outcomes == known
    )


def _forces(result: RaceResult) -> tuple[str, bool, str]:
    """Compare every recorded acceleration with the limits of the car on a straight."""
    margin = np.inf
    share = 1.0 - result.settings.slipstream.reduction
    for name, car in zip(result.names, result.cars.cars, strict=True):
        place, dynamics = result.positions(name), car.plan.dynamics
        # In the closest wake, less drag leaves more to accelerate.
        helped = copy.copy(dynamics)
        helped.drag_factor *= share
        change = place["acceleration_mps2"]
        before = np.maximum(place["speed_mps"] - change * result.settings.time_step_s, 0.0) ** 2
        for u, a in zip(before.tolist(), change.tolist(), strict=True):
            most = helped.max_acceleration(max(0.25, u), 0.0)
            least = -dynamics.max_deceleration(max(0.25, u), 0.0)
            margin = min(margin, most - a, a - least)
    return (
        "accélérations admissibles",
        bool(margin >= -_ROUNDING_MPS2),
        f"dépassement de la limite : {max(0.0, -margin):.1e} m/s² au plus",
    )


def _outings(result: RaceResult) -> tuple[str, bool, str]:
    """Look for cars whose centre is off the track without any event that says so."""
    told = {(e.cars[0], e.lap) for e in result.events if e.type is EventType.OFF_TRACK}
    silent = 0
    for name in result.names:
        place = result.positions(name)
        left, right = result.cars.track.widths(place["track_distance_m"])
        offset = place["lateral_offset_m"]
        for lap in np.unique(place["lap"][(offset > left) | (offset < -right)]).tolist():
            silent += (name, lap) not in told
    return "sorties de piste signalées", not silent, f"{len(told)} sortie(s), {silent} oubliée(s)"


def standing_start() -> _Checks:
    result = load_race("standing_start").run()
    step = result.settings.time_step_s
    moves = {e.cars[0]: e.time_s for e in result.events if e.type is EventType.START_REACTION}
    early = [
        name
        for name, reaction in zip(result.names, result.reactions_s, strict=True)
        if moves[name] < reaction - 1e-9 or moves[name] > reaction + 1.5 * step
    ]
    slowest = [result.positions(name)["speed_mps"][0] for name in result.names]
    ratio = start_ratio()
    return [
        *_common(result),
        ("départ de zéro", not any(slowest), "vitesse nulle sur la grille"),
        (
            "aucun départ anticipé",
            not early,
            f"réactions de {min(result.reactions_s):.2f} à {max(result.reactions_s):.2f} s",
        ),
        (
            "départ comparé au moteur",
            0.0 <= ratio - 1.0 <= START_TOLERANCE,
            f"temps d'un pilote parfait à {100 * (ratio - 1.0):+.2f} % du profil idéal",
        ),
    ]


def start_ratio(track: str = "technical", car: str = "touring_race") -> float:
    """Time of a standing start by a perfect driver, divided by the one of the ideal profile.

    Both cover the straight from the slot to the first braking point, on the axis. The ideal profile
    comes from the solver that ``chrono validate`` compares with the closed-form standing start.
    """
    race = RaceSimulation(track, 1, settings=RaceSettings(grid=GridSettings(columns=1)))
    race.add_entry(car, "reference", 1)
    result = race.run()
    slot = race.grid()[0]
    _, control = race.prepare()
    geometry, plan = control.lines.geometry, control.cars[0].plan
    first = -round(slot.distance_m / geometry.step_m)
    end = min(corner.braking for corner in plan.corners)
    nodes = np.arange(-first, geometry.count) % geometry.count
    ideal = solve_open_profile(
        plan.dynamics, geometry.curvature_1pm[nodes], geometry.step_m, initial_speed_mps=0.0
    )
    place = result.positions(result.names[0])
    until = end * geometry.step_m
    driven = float(np.interp(until, place["progress_m"], place["time_s"])) - result.reactions_s[0]
    return driven / float(ideal.duration_s[: first + end].sum())


#: Rounding error (m/s²) accepted when a recorded acceleration is compared with a limit.
_ROUNDING_MPS2 = 1e-6
#: Largest relative error of the speed of a car in a wake, against the closed-form solution.
WAKE_TOLERANCE = 1e-3
#: Speed (m/s) from which the power alone limits the car of this comparison.
_POWER_MPS = 60.0


def slipstream() -> _Checks:
    checks: _Checks = []
    for share in (1.0, 0.85, 0.7):
        error, top = wake_error(share)
        checks.append(
            (
                f"vitesse avec {100 * share:.0f} % de la traînée",
                error <= WAKE_TOLERANCE,
                f"écart de {100 * error:.3f} % à la solution exacte, {3.6 * top:.1f} km/h au bout",
            )
        )
    return checks


def wake_error(share: float) -> tuple[float, float]:
    """Drive a car that keeps a share of its drag along a straight of 7 km.

    Return the largest relative error of its speed, against the solution of the equation of motion
    at constant power, and its last speed. With ``k`` the drag divided by the square of the speed::

        v³ = P/k - (P/k - v0³) exp(-3 k (x - x0) / m)

    The expected values only use the parameters of the car, not the physics of the engine.
    """
    car = reference_vehicle(resistances=False, downforce=False)
    car = car.with_overrides({"aerodynamics.drag_coefficient": DRAG_AREA})
    straight = 7000.0
    bend = {"type": "corner", "radius_m": 300.0, "angle_deg": 180.0}
    track = track_from_dict(
        {
            "id": "long_straights",
            "name": "Longues lignes droites",
            "width_m": 12.0,
            "segments": [{"type": "straight", "length_m": straight}, bend] * 2,
        }
    )
    settings = SimulationSettings(step_m=2.0)
    lines = RaceLines(PathGeometry(track, settings.step_m), 2.0)
    simulation = MultiCarSimulation(
        [CarEntry(car, track, load_driver("reference"))],
        interactions=Rolling(lines, share, slot=(lines.AXIS, -10.0)),
        settings=settings,
    )
    # Well before the braking for the corner.
    result = simulation.run(until_s=80.0).cars[0].positions
    place, speed = result.progress_m, result.speed_mps
    part = (speed >= _POWER_MPS) & (place < straight - 700.0)
    x, v = place[part], speed[part]
    k = 0.5 * AIR_DENSITY * DRAG_AREA * share
    limit = POWER_W / k
    exact = np.cbrt(limit - (limit - v[0] ** 3) * np.exp(-3.0 * k * (x - x[0]) / MASS))
    return float(np.abs(v / exact - 1.0).max()), float(v[-1])


def queue() -> _Checks:
    result = load_race("queue").run()
    orders = [tuple(line.car for line in lines) for time, lines in result.history if time > 60.0]
    return [
        *_common(result),
        ("aucune tentative", not result.attempts, "dépassements interdits par le réglage"),
        (
            "ordre constant après le premier tour",
            len(set(orders)) == 1,
            f"{len(orders)} classements provisoires comparés",
        ),
    ]


def overtake() -> _Checks:
    result = load_race("overtake").run()
    won = [a for a in result.attempts if a.outcome is Outcome.SUCCESS]
    winner = result.classification[0]
    changes = [e for e in result.events if e.type is EventType.POSITION_CHANGE]
    late = all(
        any(abs(e.time_s - a.ended_s) < 1.0 for e in changes) for a in won if a.ended_s is not None
    )
    return [
        *_common(result),
        ("dépassement simulé", bool(won), f"{len(result.attempts)} tentative(s)"),
        ("position gagnée après le dépassement", late, f"{len(changes)} changement(s)"),
        ("voiture plus rapide devant", winner.grid == 2, f"vainqueur : {winner.car}"),
    ]


def sprint() -> _Checks:
    race = load_race("sprint")
    first, second = race.run(), _shuffled(race).run()
    return [
        *_common(first),
        (
            "même course dans un autre ordre d'inscription",
            first.digest == second.digest,
            f"empreinte {first.digest}",
        ),
        ("vainqueur au bout des tours", first.classification[0].laps == race.laps, ""),
    ]


def _shuffled(race: RaceSimulation) -> RaceSimulation:
    """The same race, with its cars entered from the last one to the first one."""
    other = RaceSimulation(race.track, race.laps, race.seed, settings=race.settings)
    for place, entry in reversed(list(enumerate(race.starters(), start=1))):
        other.add_entry(entry.vehicle, entry.driver, entry.number, grid=place)
    return other


def full_race() -> _Checks:
    result = load_race("full_race").run()
    classified = sum(line.position is not None for line in result.classification)
    flagged = sum(line.total_time_s is not None for line in result.classification)
    return [
        *_common(result),
        ("vingt voitures à l'arrivée", flagged == 20, f"{classified} classées"),
    ]


class Rolling:
    """Cars of the races that ignore one another, and keep a given share of their drag."""

    def __init__(
        self, lines: RaceLines, share: float = 1.0, slot: tuple[int, float] | None = None
    ) -> None:
        """Without a ``slot`` on the grid, the cars start at full speed."""
        self._lines, self._share, self._slot = lines, share, slot

    def identity(self) -> str:
        return "rolling"

    def enter(self, name: str, plan: DrivingPlan, create: Callable[..., DrivenCar]) -> DrivenCar:
        del name
        car = create(RacingCar, pace=RacePace(plan, self._lines), slot=self._slot)
        assert isinstance(car, RacingCar)  # noqa: S101 - built just above
        car.set_drag_share(self._share)
        return car

    def decide(self, steps: int) -> None:
        """Nobody looks at anybody."""

    def settle(self, steps: int) -> None:
        """Nothing links the cars."""


def regression() -> _Checks:
    """The cars of the races, without any neighbour, drive the laps of the engine of the drivers."""
    track, laps = load_track("technical"), 3
    couples = (("touring_race", "racer_bold"), ("prototype", "cautious"), ("club_sport", "erratic"))
    entries = [CarEntry(load_vehicle(v), track, load_driver(d), seed=5) for v, d in couples]
    widest = max(entry.vehicle.body.width_m for entry in entries if entry.vehicle.body)
    lines = RaceLines(PathGeometry(track, SimulationSettings().step_m), widest)
    known = MultiCarSimulation(entries, laps=laps).run()
    raced = MultiCarSimulation(entries, laps=laps, interactions=Rolling(lines)).run()
    checks: _Checks = []
    for a, b in zip(known.cars, raced.cars, strict=True):
        same = all(
            np.array_equal(getattr(a.positions, name), getattr(b.positions, name))
            for name in ("progress_m", "lateral_offset_m", "speed_mps")
        )
        times = [lap.lap_time_s for lap in a.laps] == [lap.lap_time_s for lap in b.laps]
        name = f"{a.vehicle.id}, {a.driver.id} : même trace au bit près"
        checks.append((name, same and times, f"{laps} tours, trois grandeurs comparées"))
    return checks


SCENARIOS: Mapping[str, Callable[[], _Checks]] = {
    "standing_start": standing_start,
    "slipstream": slipstream,
    "queue": queue,
    "overtake": overtake,
    "sprint": sprint,
    "full_race": full_race,
    "regression": regression,
}
