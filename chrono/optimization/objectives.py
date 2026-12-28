"""Quantities to minimise, with their derivatives."""

from __future__ import annotations

from typing import Protocol

import numpy as np

from chrono.core.errors import SolverError, TrackGeometryError
from chrono.optimization.problem import TrajectoryProblem
from chrono.physics.environment import Environment
from chrono.physics.selection import create_dynamics
from chrono.simulation.sensitivity import lap_time_gradient
from chrono.simulation.settings import SimulationSettings
from chrono.simulation.speed_profile import solve_closed_profile
from chrono.tracks.geometry import FloatArray
from chrono.vehicles.model import Vehicle


class Objective(Protocol):
    """Function of the unknowns of a problem."""

    @property
    def name(self) -> str: ...

    @property
    def unit(self) -> str: ...

    def __call__(self, unknowns: FloatArray) -> tuple[float, FloatArray]:
        """Value and gradient."""
        ...


class SquaredCurvature:
    """``∫ κ² ds`` along the trajectory (1/m). It only depends on the track."""

    name = "curvature"
    unit = "1/m"

    def __init__(self, problem: TrajectoryProblem) -> None:
        self.problem = problem

    def __call__(self, unknowns: FloatArray) -> tuple[float, FloatArray]:
        path = self.problem.geometry(unknowns)
        squared = path.curvature**2
        mean = 0.5 * (squared + np.roll(squared, -1))
        length = path.segment_length
        gradient = self.problem.pull_back(
            path, path.curvature * (length + np.roll(length, 1)), mean
        )
        return float((mean * length).sum()), gradient


class LapTime:
    """Lap time (s) given by the solver, on the coarse mesh of the problem.

    A trajectory on which the solver fails gets ``penalty`` and no gradient, so the line search of
    the optimiser steps back from it.
    """

    name = "lap_time"
    unit = "s"

    def __init__(
        self,
        problem: TrajectoryProblem,
        vehicle: Vehicle,
        environment: Environment | None = None,
        settings: SimulationSettings | None = None,
        penalty: float = 1e4,
    ) -> None:
        self.problem = problem
        self.settings = settings or SimulationSettings()
        self.dynamics = create_dynamics(vehicle, environment, self.settings.physics_model)
        self.penalty = penalty
        #: Number of trajectories on which the solver failed.
        self.failures = 0

    def __call__(self, unknowns: FloatArray) -> tuple[float, FloatArray]:
        try:
            path = self.problem.geometry(unknowns)
            profile = solve_closed_profile(
                self.dynamics, path.curvature, path.segment_length, self.settings
            )
        except (SolverError, TrackGeometryError):
            self.failures += 1
            return self.penalty, np.zeros(len(unknowns))
        gradient = lap_time_gradient(self.dynamics, profile)
        return profile.total_time_s, self.problem.pull_back(
            path, gradient.curvature, gradient.segment_length
        )
