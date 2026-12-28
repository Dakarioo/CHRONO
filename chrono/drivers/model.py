"""Parameters of the virtual drivers.

They describe how a driver decides and acts. None of them is a lap time or a factor applied to one:
the lap time is the result of the simulated driving.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from chrono._version import DRIVER_MODEL_VERSION
from chrono.core.checks import check_identifier, check_number
from chrono.core.config import check_keys
from chrono.core.errors import ConfigurationError

#: Largest grip that a driver may believe to have, compared with the real one.
MAXIMUM_BELIEVED_GRIP = 1.1


@dataclass(frozen=True, slots=True)
class Driver:
    """A virtual driver. The default values describe a perfect one."""

    id: str
    name: str
    description: str = ""
    #: Share of the grip of the car that the driver aims at, on average.
    grip_usage: float = 1.0
    #: Standard deviation of that share from one corner to the next: the lack of regularity.
    grip_variation: float = 0.0
    #: Standard deviation (s) of the braking points: at 50 m/s, 0.04 s are 2 m.
    braking_precision_s: float = 0.0
    #: Delay (s) before the driver reacts to a deviation of speed or position, or to a slide.
    reaction_time_s: float = 0.0
    #: Time (s) taken to go from no brake to the hardest braking of the lap, and back.
    command_time_s: float = 0.0
    #: Standard deviation (m) of the distance to the intended line.
    lateral_precision_m: float = 0.0
    #: Probability of a mistake in each braking zone.
    mistake_probability: float = 0.0
    #: Mean time (s) by which a mistake delays the braking.
    mistake_delay_s: float = 0.0
    #: Default seed of the random draws.
    seed: int = 0
    #: Systematic shift (s) of the braking points, negative for a driver who always brakes early.
    braking_bias_s: float = 0.0

    def __post_init__(self) -> None:
        check_identifier("id", self.id)
        for name in ("name", "description"):
            if not isinstance(getattr(self, name), str):
                raise ConfigurationError(f"{name} : texte attendu")
        for name, lowest, highest in (
            ("grip_usage", 0.5, 1.0),
            ("grip_variation", 0.0, 0.1),
            ("braking_precision_s", 0.0, 0.5),
            ("reaction_time_s", 0.0, 0.5),
            ("command_time_s", 0.0, 1.0),
            ("lateral_precision_m", 0.0, 1.0),
            ("mistake_probability", 0.0, 1.0),
            ("mistake_delay_s", 0.0, 1.0),
            ("braking_bias_s", -0.5, 0.5),
        ):
            check_number(name, getattr(self, name), ge=lowest, le=highest)
        check_seed("seed", self.seed)
        if self.mistake_probability > 0 and self.mistake_delay_s == 0:
            raise ConfigurationError(
                "mistake_probability : sans « mistake_delay_s », ces erreurs n'auraient aucun effet"
            )

    @property
    def model_version(self) -> str:
        """Oldest version of the driver model that describes this driver.

        A driver without systematic shift behaves exactly as in the version 1.0.0, and his sessions
        keep their identifiers.
        """
        return DRIVER_MODEL_VERSION if self.braking_bias_s else "1.0.0"

    def identity(self) -> dict[str, Any]:
        """Parameters that enter the identifiers of the sessions."""
        values = self.to_dict()
        if not self.braking_bias_s:
            del values["braking_bias_s"]
        return values

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Driver:
        """Build a driver from a mapping, refusing missing and unknown fields."""
        fields = {field.name for field in dataclasses.fields(cls)}
        required = {"id", "name"}
        check_keys(data, "pilote", required=required, optional=fields - required)
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        """Plain values, accepted back by :meth:`from_dict`."""
        return dataclasses.asdict(self)

    def with_overrides(self, **values: Any) -> Driver:
        """Copy of the driver with some parameters replaced, all checks included."""
        return Driver.from_dict(self.to_dict() | values)


def check_seed(name: str, value: object) -> None:
    """Seeds are non-negative integers."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigurationError(f"{name} : entier positif ou nul attendu, reçu {value!r}")
