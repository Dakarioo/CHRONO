"""Ambient conditions, constant during a simulation."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any

from chrono.core.checks import check_number


@dataclass(frozen=True, slots=True)
class Environment:
    """Defaults: standard gravity and ISA air density at sea level."""

    gravity_mps2: float = 9.80665
    air_density_kgpm3: float = 1.225
    #: Multiplies the grip of the tyres, 1.0 being the reference surface.
    grip_multiplier: float = 1.0

    def __post_init__(self) -> None:
        check_number("environment.gravity_mps2", self.gravity_mps2, gt=0, le=30)
        check_number("environment.air_density_kgpm3", self.air_density_kgpm3, ge=0, le=5)
        check_number("environment.grip_multiplier", self.grip_multiplier, gt=0, le=2)

    def to_dict(self) -> dict[str, Any]:
        """Plain values for the exports."""
        return dataclasses.asdict(self)
