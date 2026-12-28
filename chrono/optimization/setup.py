"""Search of the setup of a car for a given path."""

from __future__ import annotations

import csv
import dataclasses
import itertools
import json
import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import minimize

from chrono._version import __version__
from chrono.core.checks import check_number
from chrono.core.errors import ChronoError, ConfigurationError, ExportError, SolverError
from chrono.physics.environment import Environment
from chrono.physics.selection import create_dynamics
from chrono.simulation.lap import simulate_lap
from chrono.simulation.settings import SimulationSettings
from chrono.simulation.speed_profile import solve_closed_profile
from chrono.telemetry.result import LapResult
from chrono.tracks.model import LapPath, TrackMesh
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

SETUP_FORMAT_VERSION = "1.0.0"
PARAMETERS = ("downforce_coefficient", "final_drive_ratio", "front_brake_fraction")
#: Values tried for each parameter by the first, systematic search.
_GRID = (4, 5, 4)
#: Points of each curve of the sensitivity analysis.
_SENSITIVITY_POINTS = 9
#: A parameter closer than this share of its range to one end is reported as being at the limit.
_EDGE_SHARE = 0.01


@dataclass(frozen=True, slots=True)
class SensitivityPoint:
    """Lap time when one parameter leaves the best setup, the others being kept."""

    parameter: str
    value: float
    lap_time_s: float


@dataclass(frozen=True, eq=False)
class SetupResult:
    """Best setup found, compared with the one of the vehicle file."""

    vehicle: Vehicle
    initial: dict[str, float]
    setup: dict[str, float]
    lap: LapResult
    reference: LapResult
    #: Best lap time after each evaluation, on the mesh of the search.
    history: tuple[float, ...]
    sensitivity: tuple[SensitivityPoint, ...]
    search_step_m: float
    #: Lap times (initial, best setup) with a mesh step twice smaller than the check.
    confirmation_s: tuple[float, float]
    warnings: tuple[str, ...]
    compute_time_s: float

    @property
    def gain_s(self) -> float:
        """Reduction of the lap time, positive when faster."""
        return self.reference.lap_time_s - self.lap.lap_time_s

    @property
    def evaluations(self) -> int:
        return len(self.history)

    def summary(self) -> dict[str, Any]:
        """Content of ``setup.json``."""
        return {
            "format": "chrono-setup",
            "version": SETUP_FORMAT_VERSION,
            "chrono_version": __version__,
            "physics_model_version": self.lap.physics_model_version,
            **self.lap.track.describe(),
            "environment": dataclasses.asdict(self.lap.environment),
            "initial_setup": self.initial,
            "setup": self.setup,
            "drag_coefficient": {
                "initial": self.reference.vehicle.aerodynamics.drag_coefficient,
                "setup": self.vehicle.aerodynamics.drag_coefficient,
            },
            "result": {
                "lap_time_s": self.lap.lap_time_s,
                "reference_lap_time_s": self.reference.lap_time_s,
                "gain_s": self.gain_s,
                "max_speed_mps": self.lap.max_speed_mps,
                "reference_max_speed_mps": self.reference.max_speed_mps,
                "confirmation": {
                    "step_m": 0.5 * self.lap.settings.step_m,
                    "reference_lap_time_s": self.confirmation_s[0],
                    "lap_time_s": self.confirmation_s[1],
                },
                "global_optimum": False,
            },
            "search": {
                "step_m": self.search_step_m,
                "evaluations": self.evaluations,
                "compute_time_s": self.compute_time_s,
            },
            "sensitivity": [dataclasses.asdict(point) for point in self.sensitivity],
            "warnings": list(self.warnings),
            "vehicle": self.vehicle.to_dict(),
        }

    def export(self, directory: str | Path) -> Path:
        """Write ``setup.json``, ``sensitivity.csv``, the vehicle and the telemetry of its lap."""
        directory = Path(directory)
        self.lap.export(directory)
        texts = {"setup.json": self.summary(), "vehicle.json": self.vehicle.to_dict()}
        try:
            for name, data in texts.items():
                text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
                (directory / name).write_text(text + "\n", encoding="utf-8", newline="\n")
            with (directory / "sensitivity.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(["parameter", "value", "lap_time_s"])
                writer.writerows(dataclasses.astuple(point) for point in self.sensitivity)
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def current_setup(vehicle: Vehicle, model: str) -> dict[str, float]:
    """Adjustable parameters that have an effect with this physical model, with their values."""
    setup = {
        "downforce_coefficient": vehicle.aerodynamics.downforce_coefficient,
        "final_drive_ratio": vehicle.transmission.final_drive_ratio,
    }
    if vehicle.chassis is not None and model != "1.0.0":
        setup["front_brake_fraction"] = vehicle.chassis.front_brake_fraction
    return setup


def _lap_time(
    vehicle: Vehicle,
    setup: Mapping[str, float],
    mesh: TrackMesh,
    environment: Environment,
    settings: SimulationSettings,
) -> float:
    dynamics = create_dynamics(vehicle.with_setup(**setup), environment, settings.physics_model)
    return solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m, settings).total_time_s


def setup_sensitivity(
    vehicle: Vehicle,
    path: LapPath,
    *,
    share: float = 0.1,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
) -> tuple[SensitivityPoint, ...]:
    """Lap time around the present setup, one parameter at a time.

    Each parameter takes its present value, then one lower and one higher by ``share`` of its range
    as far as this range allows.
    """
    if vehicle.setup is None:
        raise ConfigurationError(f"{vehicle.id} : section « setup » absente, aucun réglage défini")
    check_number("share", share, gt=0, le=0.5)
    environment, settings = environment or Environment(), settings or SimulationSettings()
    model = create_dynamics(vehicle, environment, settings.physics_model).model_version
    present = current_setup(vehicle, model)
    mesh = path.mesh(settings.step_m)
    now = _lap_time(vehicle, present, mesh, environment, settings)
    points = []
    for name, value in present.items():
        low, high = getattr(vehicle.setup, name)
        points.append(SensitivityPoint(name, value, now))
        for tried in (value - share * (high - low), value + share * (high - low)):
            tried = min(high, max(low, tried))
            if tried != value:
                time_s = _lap_time(vehicle, present | {name: tried}, mesh, environment, settings)
                points.append(SensitivityPoint(name, tried, time_s))
    return tuple(points)


def optimize_setup(
    vehicle: Vehicle,
    path: LapPath,
    *,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
    search_step_m: float = 2.0,
    max_evaluations: int = 200,
) -> SetupResult:
    """Adjust downforce, final drive and brake balance within the ranges of the car.

    A coarse grid finds the promising area, then the Nelder-Mead method refines it with what is left
    of ``max_evaluations``. The path does not change: the best line for the new setup may differ.
    The initial setup is kept if nothing is faster. The result is the best of the setups tried.
    """
    started = time.perf_counter()
    if vehicle.setup is None:
        raise ConfigurationError(f"{vehicle.id} : section « setup » absente, aucun réglage défini")
    check_number("max_evaluations", max_evaluations, ge=10)
    environment, settings = environment or Environment(), settings or SimulationSettings()
    model = create_dynamics(vehicle, environment, settings.physics_model).model_version
    initial = current_setup(vehicle, model)
    names = list(initial)
    ranges: dict[str, tuple[float, float]] = {name: getattr(vehicle.setup, name) for name in names}
    low, high = np.array([ranges[name] for name in names]).T
    width = np.where(high > low, high - low, 1.0)
    mesh = path.mesh(search_step_m)
    history: list[float] = []
    failures = 0
    best_time, best = np.inf, dict(initial)

    def lap_time(setup: Mapping[str, float]) -> float:
        return _lap_time(vehicle, setup, mesh, environment, settings)

    def evaluate(position: np.ndarray) -> float:
        nonlocal best_time, best, failures
        values = np.clip(low + position * width, low, high)
        setup = dict(zip(names, values.tolist(), strict=True))
        try:
            value = lap_time(setup)
        except ChronoError:
            failures += 1
            value = 1e4
        if value < best_time:
            best_time, best = value, setup
        history.append(best_time)
        return value

    def position_of(setup: Mapping[str, float]) -> np.ndarray:
        return np.asarray((np.array([setup[name] for name in names]) - low) / width)

    initial_time = evaluate(np.clip(position_of(initial), 0.0, 1.0))
    axes = [np.linspace(0.0, 1.0, count) for count in _GRID[: len(names)]]
    for point in itertools.islice(itertools.product(*axes), max(0, max_evaluations // 2)):
        evaluate(np.array(point))
    start = position_of(best)
    # The simplex starts inside the unit cube, one third of a grid cell wide.
    simplex = np.vstack([start, start + np.diag(np.where(start < 0.5, 0.1, -0.1))])
    search = minimize(
        evaluate,
        start,
        method="Nelder-Mead",
        bounds=[(0.0, 1.0)] * len(names),
        options={
            "initial_simplex": simplex,
            "maxfev": max(1, max_evaluations - len(history)),
            "xatol": 1e-3,
            "fatol": 1e-5,
        },
    )

    warnings = [] if search.success else ["budget d'évaluations épuisé avant la convergence"]
    if failures:
        warnings.append(f"{failures} réglages refusés par le solveur")

    def simulate(car: Vehicle, step_m: float) -> LapResult:
        finer = dataclasses.replace(settings, step_m=step_m)
        return simulate_lap(car, path, environment=environment, settings=finer)

    tuned = vehicle.with_setup(**best)
    reference, lap = (simulate(car, settings.step_m) for car in (vehicle, tuned))
    fine = [simulate(car, 0.5 * settings.step_m).lap_time_s for car in (vehicle, tuned)]
    if best_time >= initial_time or lap.lap_time_s >= reference.lap_time_s or fine[1] >= fine[0]:
        tuned, lap, best, fine = vehicle, reference, dict(initial), [fine[0], fine[0]]
        warnings.append("aucun réglage plus rapide que le réglage initial : il est conservé")
    for name in names:
        share = float(position_of(best)[names.index(name)])
        if min(share, 1.0 - share) < _EDGE_SHARE and ranges[name][0] < ranges[name][1]:
            warnings.append(
                f"{name} en limite de plage ({best[name]:.3f}) : le gain dépend de cette plage"
            )

    sensitivity = []
    for name in names:
        for value in np.linspace(ranges[name][0], ranges[name][1], _SENSITIVITY_POINTS).tolist():
            try:
                sensitivity.append(SensitivityPoint(name, value, lap_time(best | {name: value})))
            except SolverError:
                warnings.append(f"sensibilité : aucun tour pour {name} = {value:.3f}")
    result = SetupResult(
        vehicle=tuned,
        initial=initial,
        setup=best,
        lap=lap,
        reference=reference,
        history=tuple(history),
        sensitivity=tuple(sensitivity),
        search_step_m=search_step_m,
        confirmation_s=(fine[0], fine[1]),
        warnings=tuple(warnings),
        compute_time_s=time.perf_counter() - started,
    )
    logger.info("%s sur %s : réglage %s, gain de %.3f s", vehicle.id, path.id, best, result.gain_s)
    return result
