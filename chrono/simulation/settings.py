"""Numerical settings of a simulation."""

from __future__ import annotations

from dataclasses import dataclass

from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError
from chrono.physics.selection import AUTO, PHYSICS_MODELS


@dataclass(frozen=True, slots=True)
class SimulationSettings:
    """The default step keeps the bundled laps within 0.1 % of their limit on a fine mesh."""

    #: Largest distance (m) between two nodes. It is reduced to divide the lap exactly.
    step_m: float = 0.5
    #: The periodic sweeps stop when ``v²`` changes by less than this (m²/s²) at the closure.
    closure_tolerance: float = 1e-9
    #: Number of laps after which the periodic sweeps are declared not converged.
    max_sweeps: int = 200
    #: Version of the physical model, or ``auto``: 2.x for the vehicles that have a chassis section.
    physics_model: str = AUTO

    def __post_init__(self) -> None:
        check_number("settings.step_m", self.step_m, gt=0, le=50)
        check_number("settings.closure_tolerance", self.closure_tolerance, gt=0, le=1e-3)
        check_number("settings.max_sweeps", self.max_sweeps, ge=2)
        if not isinstance(self.max_sweeps, int):
            raise ConfigurationError("settings.max_sweeps : entier attendu")
        if self.physics_model not in (AUTO, *PHYSICS_MODELS):
            raise ConfigurationError(
                f"settings.physics_model : {AUTO}, {', '.join(PHYSICS_MODELS)} attendu, "
                f"reçu {self.physics_model!r}"
            )
