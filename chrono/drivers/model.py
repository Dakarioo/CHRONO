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
from chrono.core.config import as_mapping, check_keys
from chrono.core.errors import ConfigurationError

#: Largest grip that a driver may believe to have, compared with the real one.
MAXIMUM_BELIEVED_GRIP = 1.1


@dataclass(frozen=True, slots=True)
class RaceCraft:
    """How a driver behaves among other cars. It changes nothing for a car that drives alone."""

    #: Time (s) that the driver leaves between the car ahead and his own at the same place.
    following_time_s: float = 0.5
    #: Distance (m) kept between the two cars, bumper to bumper, on top of that time.
    minimum_gap_m: float = 1.5
    #: Lead (m) over the other car, centre to centre, that the driver wants to foresee at the end of
    #: a manoeuvre before trying it. Negative for a driver who tries with less than that.
    overtaking_lead_m: float = 1.0
    #: Mean time (s) between the start signal and the first move, and its standard deviation.
    start_reaction_s: float = 0.25
    start_variation_s: float = 0.04

    def __post_init__(self) -> None:
        for name, lowest, highest in (
            ("following_time_s", 0.2, 5.0),
            ("minimum_gap_m", 0.5, 20.0),
            ("overtaking_lead_m", -5.0, 50.0),
            ("start_reaction_s", 0.1, 5.0),
            ("start_variation_s", 0.0, 1.0),
        ):
            check_number(f"race.{name}", getattr(self, name), ge=lowest, le=highest)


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
    #: Standard deviation of a slow drift of the share of the grip aimed at. It takes a new value on
    #: the line and moves steadily from one to the next: the pace of a driver comes and goes over
    #: several laps. See :mod:`chrono.drivers.pace`.
    pace_variation: float = 0.0
    #: Share of the drift that is still there one lap later.
    pace_memory: float = 0.7
    #: Behaviour among other cars, ``None`` for the default one.
    race: RaceCraft | None = None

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
            ("pace_variation", 0.0, 0.1),
            ("pace_memory", 0.0, 0.99),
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

        A driver without systematic shift nor slow drift behaves exactly as in the version 1.0.0,
        and his sessions keep their identifiers.
        """
        if self.pace_variation:
            return DRIVER_MODEL_VERSION
        return "1.1.0" if self.braking_bias_s else "1.0.0"

    @property
    def craft(self) -> RaceCraft:
        return self.race or RaceCraft()

    def identity(self) -> dict[str, Any]:
        """Parameters that may change the laps of a lone car: they enter the identifiers."""
        values = self.to_dict()
        values.pop("race", None)
        if not self.braking_bias_s:
            del values["braking_bias_s"]
        return values

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Driver:
        """Build a driver from a mapping, refusing missing and unknown fields."""
        fields = {field.name for field in dataclasses.fields(cls)}
        required = {"id", "name"}
        check_keys(data, "pilote", required=required, optional=fields - required)
        values = dict(data)
        if values.get("race") is not None:
            names = {field.name for field in dataclasses.fields(RaceCraft)}
            craft = as_mapping(values["race"], "race")
            check_keys(craft, "race", required=(), optional=names)
            values["race"] = RaceCraft(**craft)
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        """Plain values, accepted back by :meth:`from_dict`.

        What the driver does not use is left out: the files of the older drivers do not change.
        """
        values = dataclasses.asdict(self)
        if self.race is None:
            del values["race"]
        if not self.pace_variation:
            del values["pace_variation"], values["pace_memory"]
        return values

    def with_overrides(self, **values: Any) -> Driver:
        """Copy of the driver with some parameters replaced, all checks included."""
        return Driver.from_dict(self.to_dict() | values)


def check_seed(name: str, value: object) -> None:
    """Seeds are non-negative integers."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigurationError(f"{name} : entier positif ou nul attendu, reçu {value!r}")
