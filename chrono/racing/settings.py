"""Settings of a race: grid, rules, wakes and numerical choices."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from chrono.core.checks import check_number
from chrono.core.config import as_mapping, check_keys
from chrono.core.errors import ConfigurationError
from chrono.racing.classification import RaceRules
from chrono.racing.grid import GridSettings
from chrono.racing.slipstream import Slipstream

_PARTS: dict[str, type[Any]] = {
    "grid": GridSettings,
    "rules": RaceRules,
    "slipstream": Slipstream,
}


@dataclass(frozen=True, slots=True)
class RaceSettings:
    """Everything that is common to all the cars of a race, besides the track and the weather."""

    grid: GridSettings = field(default_factory=GridSettings)
    rules: RaceRules = field(default_factory=RaceRules)
    slipstream: Slipstream = field(default_factory=Slipstream)
    #: Whether the drivers may try to pass. Without it, they follow one another.
    overtaking: bool = True
    #: Share of the way to the first braking point of a car during which it keeps its column.
    hold_share: float = 0.6
    #: Time step (s) of the physics, and time between two decisions of the drivers.
    time_step_s: float = 0.01
    decision_period_s: float = 0.1
    #: Time (s) between two recorded positions, and between two recorded classifications.
    sampling_s: float = 0.1
    history_s: float = 1.0

    def __post_init__(self) -> None:
        for name, kind in _PARTS.items():
            if not isinstance(getattr(self, name), kind):
                raise ConfigurationError(f"{name} : {kind.__name__} attendu")
        if not isinstance(self.overtaking, bool):
            raise ConfigurationError("overtaking : vrai ou faux attendu")
        check_number("hold_share", self.hold_share, ge=0, le=1)
        check_number("time_step_s", self.time_step_s, gt=0, le=0.05)
        for name in ("decision_period_s", "sampling_s", "history_s"):
            check_number(name, getattr(self, name), ge=self.time_step_s, le=60)
            self.steps(name)
        if self.decision_period_s > 0.5:
            raise ConfigurationError("decision_period_s : au plus 0.5 s attendu")

    def steps(self, name: str) -> int:
        """Number of time steps in one of the durations, which must hold a whole number of them."""
        duration = float(getattr(self, name))
        count = round(duration / self.time_step_s)
        if count < 1 or abs(duration - count * self.time_step_s) > 1e-6 * self.time_step_s:
            raise ConfigurationError(
                f"{name} : nombre entier de pas de {self.time_step_s} s attendu, reçu {duration}"
            )
        return count

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RaceSettings:
        """Build the settings from a mapping, refusing unknown fields."""
        check_keys(
            data, "réglages", required=(), optional=[f.name for f in dataclasses.fields(cls)]
        )
        values = dict(data)
        for name, kind in _PARTS.items():
            if name in values:
                part = as_mapping(values[name], name)
                check_keys(
                    part, name, required=(), optional=[f.name for f in dataclasses.fields(kind)]
                )
                values[name] = kind(**part)
        return cls(**values)
