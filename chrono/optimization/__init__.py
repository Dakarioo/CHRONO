"""Search of better trajectories and setups. Every result is a local optimum."""

from chrono.optimization import objectives
from chrono.optimization.methods import Search, minimise_curvature, minimise_with_metric
from chrono.optimization.objectives import LapTime, Objective, SquaredCurvature
from chrono.optimization.problem import TrajectoryProblem
from chrono.optimization.setup import (
    SensitivityPoint,
    SetupResult,
    optimize_setup,
    setup_sensitivity,
)
from chrono.optimization.trajectory import (
    OPTIMIZATION_FORMAT_VERSION,
    Candidate,
    ObjectiveName,
    OptimizationResult,
    optimize_trajectory,
)

__all__ = [
    "OPTIMIZATION_FORMAT_VERSION",
    "Candidate",
    "LapTime",
    "Objective",
    "ObjectiveName",
    "OptimizationResult",
    "Search",
    "SensitivityPoint",
    "SetupResult",
    "SquaredCurvature",
    "TrajectoryProblem",
    "minimise_curvature",
    "minimise_with_metric",
    "objectives",
    "optimize_setup",
    "optimize_trajectory",
    "setup_sensitivity",
]
