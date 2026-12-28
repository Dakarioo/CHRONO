"""Search of a faster trajectory: starts, budget, checks and result."""

from __future__ import annotations

import csv
import dataclasses
import json
import logging
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

import numpy as np

from chrono._version import __version__
from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError, ExportError, SolverError
from chrono.optimization.methods import Search, minimise_curvature, minimise_with_metric
from chrono.optimization.objectives import LapTime
from chrono.optimization.problem import TrajectoryProblem
from chrono.physics.environment import Environment
from chrono.simulation.lap import simulate_lap
from chrono.simulation.settings import SimulationSettings
from chrono.telemetry.result import LapResult
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import Track
from chrono.trajectories.model import (
    DEFAULT_MARGIN_M,
    DEFAULT_SPACING_M,
    Trajectory,
    constant_offset,
)
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

ObjectiveName = Literal["lap_time", "curvature"]
#: Version of ``optimization.json`` and ``convergence.csv``. Since the version 1.1, each start has a
#: single search: the one named ``final`` in the version 1.0 does not exist any more.
OPTIMIZATION_FORMAT_VERSION = "1.1.0"
#: Standard deviation (m) of the disturbance that gives the last starting point.
_PERTURBATION_M = 1.0
#: Fewer evaluations than this cannot finish a search: another start is then not worth trying.
_SHORTEST_SEARCH = 50
#: The gain must reach this share of its value on a mesh twice finer.
_CONFIRMED_SHARE = 0.9


@dataclass(frozen=True, slots=True)
class Candidate:
    """Trajectory met during the search, checked with the settings of a normal simulation."""

    name: str
    trajectory: Trajectory
    #: ``None`` when the trajectory is refused.
    lap_time_s: float | None
    max_curvature_1pm: float
    length_m: float
    evaluations: int
    #: Reasons of the refusal.
    problems: tuple[str, ...] = ()


@dataclass(frozen=True, eq=False)
class OptimizationResult:
    """Best trajectory found, compared with the centerline.

    The search is local. Nothing proves that a better trajectory does not exist.
    """

    objective: ObjectiveName
    problem: TrajectoryProblem
    #: Lap on the best valid trajectory. If nothing beats the centerline, it is the centerline.
    lap: LapResult
    reference: LapResult
    trajectory: Trajectory
    candidates: tuple[Candidate, ...]
    #: Progress of each search, by name of its starting point.
    searches: dict[str, Search]
    #: Lap times (centerline, best trajectory) with a mesh step twice smaller.
    confirmation_s: tuple[float, float]
    #: Number of trajectories on which the solver failed during the search.
    failures: int
    seed: int
    converged: bool
    message: str
    warnings: tuple[str, ...]
    compute_time_s: float

    @property
    def improved(self) -> bool:
        return self.lap.lap_time_s < self.reference.lap_time_s

    @property
    def gain_s(self) -> float:
        """Reduction of the lap time compared with the centerline, positive when faster."""
        return self.reference.lap_time_s - self.lap.lap_time_s

    @property
    def gain_percent(self) -> float:
        return 100.0 * self.gain_s / self.reference.lap_time_s

    @property
    def evaluations(self) -> int:
        """Number of trajectories evaluated by all the searches."""
        return sum(search.evaluations for search in self.searches.values())

    def summary(self) -> dict[str, Any]:
        """Content of ``optimization.json``."""
        return {
            "format": "chrono-optimization",
            "version": OPTIMIZATION_FORMAT_VERSION,
            "chrono_version": __version__,
            "physics_model_version": self.lap.physics_model_version,
            "objective": self.objective,
            "vehicle": self.lap.vehicle.to_dict(),
            "track": {"id": self.problem.track.id, "name": self.problem.track.name},
            "environment": dataclasses.asdict(self.lap.environment),
            "parameters": {
                "margin_m": self.problem.margin_m,
                "spacing_m": self.problem.spacing_m,
                "unknowns": self.problem.size,
                "search_step_m": self.problem.step_m,
                "check_step_m": self.lap.settings.step_m,
                "seed": self.seed,
            },
            "result": {
                "trajectory": self.trajectory.id,
                "simulation_id": self.lap.simulation_id,
                "improved": self.improved,
                "lap_time_s": self.lap.lap_time_s,
                "reference_lap_time_s": self.reference.lap_time_s,
                "gain_s": self.gain_s,
                "gain_percent": self.gain_percent,
                "confirmation": {
                    "step_m": 0.5 * self.lap.settings.step_m,
                    "reference_lap_time_s": self.confirmation_s[0],
                    "lap_time_s": self.confirmation_s[1],
                },
                "geometry": dataclasses.asdict(self.trajectory.report),
                "global_optimum": False,
            },
            "search": {
                "converged": self.converged,
                "message": self.message,
                "evaluations": self.evaluations,
                "solver_failures": self.failures,
                "compute_time_s": self.compute_time_s,
                "candidates": [
                    {
                        "name": candidate.name,
                        "lap_time_s": candidate.lap_time_s,
                        "length_m": candidate.length_m,
                        "max_curvature_1pm": candidate.max_curvature_1pm,
                        "evaluations": candidate.evaluations,
                        "problems": list(candidate.problems),
                    }
                    for candidate in self.candidates
                ],
            },
            "warnings": list(self.warnings),
        }

    def export(self, directory: str | Path) -> Path:
        """Write the search, the trajectory and the telemetry of its lap in ``directory``."""
        directory = Path(directory)
        self.lap.export(directory)
        self.trajectory.export(directory)
        try:
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            (directory / "optimization.json").write_text(
                text + "\n", encoding="utf-8", newline="\n"
            )
            with (directory / "convergence.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(["start", "evaluation", "best_value"])
                for name, search in self.searches.items():
                    writer.writerows(
                        [name, index, f"{value:.10g}"]
                        for index, value in enumerate(search.history, start=1)
                    )
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def optimize_trajectory(
    vehicle: Vehicle,
    track: Track,
    objective: ObjectiveName = "lap_time",
    *,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
    margin_m: float = DEFAULT_MARGIN_M,
    spacing_m: float = DEFAULT_SPACING_M,
    search_step_m: float = 2.0,
    max_evaluations: int = 300,
    seed: int = 0,
) -> OptimizationResult:
    """Look for a trajectory that is better than the centerline.

    * ``curvature`` minimises ``∫ κ² ds``. It only depends on the track.
    * ``lap_time`` minimises the lap time of this vehicle, from the trajectory of minimum curvature.
      Once this search has converged, what is left of ``max_evaluations`` goes to two other starts,
      the centerline then a disturbed minimum curvature. The best trajectory wins.

    The searches use a mesh of ``search_step_m``. Every candidate is then checked: geometry, lap
    with ``settings``, and same gain on a mesh twice finer for the winner. A refused or slower
    trajectory is never returned: the centerline is kept instead. The result is a local minimum.
    """
    started = time.perf_counter()
    if objective not in get_args(ObjectiveName):
        raise ConfigurationError(
            f"objectif inconnu : {objective}. Disponibles : {', '.join(get_args(ObjectiveName))}"
        )
    check_number("max_evaluations", max_evaluations, ge=10)
    environment, settings = environment or Environment(), settings or SimulationSettings()
    problem = TrajectoryProblem(track, margin_m, spacing_m, search_step_m)
    reference = simulate_lap(vehicle, track, environment=environment, settings=settings)

    searches = {"minimum_curvature": minimise_curvature(problem)}
    failures = 0
    if objective == "lap_time":
        function = LapTime(
            problem, vehicle, environment, settings, penalty=10.0 * reference.lap_time_s
        )
        smooth = searches["minimum_curvature"].unknowns
        searches |= _search_lap_time(function, smooth, max_evaluations, seed)
        failures = function.failures
    # The search that gives the best trajectory of the objective, the only one for the curvature.
    wanted = [s for name, s in searches.items() if name != "minimum_curvature"]
    last = min(wanted, key=lambda s: s.value) if wanted else searches["minimum_curvature"]

    def simulate(path: Track | Trajectory, step_m: float) -> LapResult:
        finer = dataclasses.replace(settings, step_m=step_m)
        return simulate_lap(vehicle, path, environment=environment, settings=finer)

    candidates: list[Candidate] = []
    laps: dict[str, LapResult] = {}
    for name, search in searches.items():
        trajectory = problem.trajectory(
            search.unknowns,
            "minimum_curvature" if name == "minimum_curvature" else "minimum_time",
            start=name,
            objective=objective,
            evaluations=search.evaluations,
            search_step_m=search_step_m,
            seed=seed,
            chrono_version=__version__,
            **({} if name == "minimum_curvature" else {"vehicle": vehicle.id}),
        )
        problems = trajectory.report.problems
        if not problems:
            try:
                laps[name] = simulate(trajectory, settings.step_m)
            except SolverError as error:
                problems = (str(error),)
        candidates.append(
            Candidate(
                name=name,
                trajectory=trajectory,
                lap_time_s=laps[name].lap_time_s if name in laps else None,
                max_curvature_1pm=trajectory.report.max_curvature_1pm,
                length_m=trajectory.length_m,
                evaluations=search.evaluations,
                problems=problems,
            )
        )

    warnings = [f"{c.name} écartée : " + " ; ".join(c.problems) for c in candidates if c.problems]
    if not last.converged:
        warnings.append(f"recherche non convergée : {last.message}")
    fine_step = 0.5 * settings.step_m
    fine_reference = simulate(track, fine_step).lap_time_s
    kept, best = constant_offset(track, margin_m=margin_m), reference
    fine_best = fine_reference
    for candidate in sorted(candidates, key=lambda c: c.lap_time_s or math.inf):
        if candidate.lap_time_s is None:
            break
        gain = reference.lap_time_s - candidate.lap_time_s
        if gain <= 0 and objective == "lap_time":
            break
        fine = simulate(candidate.trajectory, fine_step).lap_time_s
        if gain > 0 and fine_reference - fine < _CONFIRMED_SHARE * gain:
            warnings.append(f"{candidate.name} : gain non confirmé avec un pas de {fine_step} m")
            if objective == "lap_time":
                continue
        kept, best, fine_best = candidate.trajectory, laps[candidate.name], fine
        break
    if best is reference:
        warnings.append("aucune trajectoire retenue : l'axe du circuit est conservé")
    elif best.lap_time_s >= reference.lap_time_s:
        warnings.append("la trajectoire de courbure minimale est plus lente que l'axe")

    result = OptimizationResult(
        objective=objective,
        problem=problem,
        lap=best,
        reference=reference,
        trajectory=kept,
        candidates=tuple(candidates),
        searches=searches,
        confirmation_s=(fine_reference, fine_best),
        failures=failures,
        seed=seed,
        converged=last.converged,
        message=last.message,
        warnings=tuple(warnings),
        compute_time_s=time.perf_counter() - started,
    )
    logger.info(
        "%s sur %s : gain de %.3f s (%d évaluations, %.1f s)",
        vehicle.id,
        track.id,
        result.gain_s,
        result.evaluations,
        result.compute_time_s,
    )
    return result


def _search_lap_time(
    function: LapTime, smooth: FloatArray, max_evaluations: int, seed: int
) -> dict[str, Search]:
    """Search from the best start until it converges, then from the others with what is left.

    A long search beats several short ones: after a few dozen evaluations, the start that leads is
    often not the one that ends first, and a search that goes on elsewhere forgets what it learned.
    ``scripts/reserves_study.py`` measures it.
    """
    problem = function.problem
    noise = np.random.default_rng(seed).normal(0.0, _PERTURBATION_M, problem.size)
    starts = {
        "from_curvature": smooth,
        "from_centerline": problem.clip(np.zeros(problem.size)),
        "from_disturbed": problem.clip(smooth + noise),
    }
    searches: dict[str, Search] = {}
    left = max_evaluations
    for name, start in starts.items():
        if searches and left < _SHORTEST_SEARCH:
            break
        searches[name] = minimise_with_metric(function, problem, start, max_evaluations=left)
        left -= searches[name].evaluations
    return searches
