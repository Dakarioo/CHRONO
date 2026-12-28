"""Vehicle parameters. These classes hold and check values; the physics lives elsewhere.

Units are part of the field names. The configuration files use the same names.
"""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from chrono.core.checks import check_identifier, check_number
from chrono.core.config import as_mapping, check_keys
from chrono.core.errors import ConfigurationError

#: Parameters accepted in the ``reserved`` section. They are stored and exported without any effect.
#: Those that the model 2.x uses are read from the ``chassis`` section only, so that a file written
#: for the model 1.x keeps its meaning.
RESERVED_PARAMETERS = frozenset(
    {
        "wheelbase_m",
        "center_of_gravity_height_m",
        "front_weight_fraction",
        "front_downforce_fraction",
        "front_brake_fraction",
        "tire_load_sensitivity",
        "rotating_mass_factor",
        "gear_shift_time_s",
    }
)


@dataclass(frozen=True, slots=True)
class Aerodynamics:
    """Constant coefficients, both referred to the frontal area."""

    drag_coefficient: float
    frontal_area_m2: float
    #: Positive towards the ground. Lift (a negative value) is outside the model.
    downforce_coefficient: float

    def __post_init__(self) -> None:
        check_number("aerodynamics.drag_coefficient", self.drag_coefficient, ge=0, le=3)
        check_number("aerodynamics.frontal_area_m2", self.frontal_area_m2, gt=0, le=10)
        check_number("aerodynamics.downforce_coefficient", self.downforce_coefficient, ge=0, le=10)


@dataclass(frozen=True, slots=True)
class Tires:
    """Grip of the four tyres seen as one contact, independent of load and temperature."""

    #: Reference grip, which is the peak lateral coefficient.
    friction_coefficient: float
    #: Peak longitudinal coefficient divided by the peak lateral one.
    longitudinal_friction_ratio: float
    rolling_resistance_coefficient: float

    def __post_init__(self) -> None:
        check_number("tires.friction_coefficient", self.friction_coefficient, gt=0, le=3)
        check_number(
            "tires.longitudinal_friction_ratio", self.longitudinal_friction_ratio, gt=0, le=2
        )
        check_number(
            "tires.rolling_resistance_coefficient",
            self.rolling_resistance_coefficient,
            ge=0,
            le=0.2,
        )


@dataclass(frozen=True, slots=True)
class Engine:
    """Full-load engine: a maximum power and a normalised power curve."""

    max_power_kw: float
    #: Pairs (engine speed in rpm, fraction of the maximum power), linear in between. The first
    #: speed is the lowest usable one and the last speed is the rev limiter.
    power_curve: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        check_number("engine.max_power_kw", self.max_power_kw, gt=0, le=5000)
        if len(self.power_curve) < 2:
            raise ConfigurationError("engine.power_curve : au moins deux points sont nécessaires")
        for rpm, fraction in self.power_curve:
            check_number("engine.power_curve (régime)", rpm, gt=0, le=30000)
            check_number("engine.power_curve (fraction)", fraction, gt=0, le=1)
        if any(a[0] >= b[0] for a, b in pairwise(self.power_curve)):
            raise ConfigurationError("engine.power_curve : régimes strictement croissants attendus")
        if max(fraction for _, fraction in self.power_curve) != 1.0:
            raise ConfigurationError("engine.power_curve : la fraction maximale doit valoir 1.0")


@dataclass(frozen=True, slots=True)
class Transmission:
    """Gearbox with ideal, instantaneous shifts."""

    efficiency: float
    gear_ratios: tuple[float, ...]
    final_drive_ratio: float
    #: Share of the total vertical load carried by the driven wheels (1.0 for all-wheel drive).
    driven_load_fraction: float

    def __post_init__(self) -> None:
        check_number("transmission.efficiency", self.efficiency, gt=0, le=1)
        check_number("transmission.final_drive_ratio", self.final_drive_ratio, gt=0, le=20)
        check_number("transmission.driven_load_fraction", self.driven_load_fraction, gt=0, le=1)
        if not self.gear_ratios:
            raise ConfigurationError(
                "transmission.gear_ratios : au moins un rapport est nécessaire"
            )
        for ratio in self.gear_ratios:
            check_number("transmission.gear_ratios", ratio, gt=0, le=20)
        if any(a <= b for a, b in pairwise(self.gear_ratios)):
            raise ConfigurationError(
                "transmission.gear_ratios : rapports strictement décroissants attendus"
            )


@dataclass(frozen=True, slots=True)
class Brakes:
    """Total force that the braking system can apply, before any grip limit."""

    max_force_n: float

    def __post_init__(self) -> None:
        check_number("brakes.max_force_n", self.max_force_n, gt=0, le=200_000)


@dataclass(frozen=True, slots=True)
class Chassis:
    """Axle by axle description. Its presence selects the physical model 2.x."""

    wheelbase_m: float
    #: Zero cancels the longitudinal load transfer.
    center_of_gravity_height_m: float
    #: Static share of the weight on the front axle, which is also its share of the lateral force.
    front_weight_fraction: float
    #: Share of the downforce on the front axle, moment of the drag included.
    front_downforce_fraction: float
    #: Share of the driving force: 0 for rear-wheel drive, 1 for front-wheel drive.
    front_drive_fraction: float
    #: Share of the braking force.
    front_brake_fraction: float
    #: Exponent ``k`` of ``μ = μ_ref (load / reference load)^-k``. Zero gives a constant grip.
    tire_load_sensitivity: float
    #: Load of one wheel (N) at which the tyres have their reference grip.
    tire_reference_load_n: float

    def __post_init__(self) -> None:
        check_number("chassis.wheelbase_m", self.wheelbase_m, gt=0, le=10)
        check_number(
            "chassis.center_of_gravity_height_m",
            self.center_of_gravity_height_m,
            ge=0,
            le=0.5 * self.wheelbase_m,
        )
        for name in ("front_weight_fraction", "front_downforce_fraction", "front_brake_fraction"):
            # An axle without any share would make its limits meaningless.
            check_number(f"chassis.{name}", getattr(self, name), ge=0.05, le=0.95)
        check_number("chassis.front_drive_fraction", self.front_drive_fraction, ge=0, le=1)
        check_number("chassis.tire_load_sensitivity", self.tire_load_sensitivity, ge=0, le=0.5)
        check_number("chassis.tire_reference_load_n", self.tire_reference_load_n, gt=0, le=100_000)


@dataclass(frozen=True, slots=True)
class Body:
    """Space that the car takes on the track, seen from above: a rectangle centred on the car.

    No lap ever uses it. It keeps the cars of a race apart, and says nothing of what a contact
    between them would do.
    """

    length_m: float
    width_m: float

    def __post_init__(self) -> None:
        check_number("body.length_m", self.length_m, gt=0, le=10)
        check_number("body.width_m", self.width_m, gt=0, le=self.length_m)


@dataclass(frozen=True, slots=True)
class SetupRanges:
    """What can be adjusted on the car, for the search of a setup. A lap never uses it.

    More downforce costs drag along the polar ``Cx = Cx_0 + K (Cz² - Cz_0²)``, where ``Cx_0`` and
    ``Cz_0`` are the coefficients of the vehicle file. The balance of the downforce is unchanged.
    """

    downforce_coefficient: tuple[float, float]
    #: ``K`` in the polar.
    induced_drag_factor: float
    final_drive_ratio: tuple[float, float]
    front_brake_fraction: tuple[float, float]

    def __post_init__(self) -> None:
        check_number("setup.induced_drag_factor", self.induced_drag_factor, ge=0, le=2)
        for name, highest in (
            ("downforce_coefficient", 10.0),
            ("final_drive_ratio", 20.0),
            ("front_brake_fraction", 0.95),
        ):
            limits = getattr(self, name)
            if len(limits) != 2:
                raise ConfigurationError(f"setup.{name} : couple [minimum, maximum] attendu")
            for value in limits:
                check_number(f"setup.{name}", value, ge=0, le=highest)
            if not limits[0] <= limits[1]:
                raise ConfigurationError(f"setup.{name} : minimum supérieur au maximum")


@dataclass(frozen=True, slots=True)
class Vehicle:
    """A complete vehicle. Instances are immutable: see :meth:`with_overrides` to vary them."""

    id: str
    name: str
    #: Mass in running order, driver included.
    mass_kg: float
    wheel_radius_m: float
    aerodynamics: Aerodynamics
    tires: Tires
    engine: Engine
    transmission: Transmission
    brakes: Brakes
    description: str = ""
    chassis: Chassis | None = None
    setup: SetupRanges | None = None
    body: Body | None = None
    reserved: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        check_identifier("id", self.id)
        for name in ("name", "description"):
            if not isinstance(getattr(self, name), str):
                raise ConfigurationError(f"{name} : texte attendu")
        check_number("mass_kg", self.mass_kg, gt=0, le=50_000)
        check_number("wheel_radius_m", self.wheel_radius_m, gt=0, le=2)
        if self.body and self.chassis and self.chassis.wheelbase_m >= self.body.length_m:
            raise ConfigurationError("body.length_m : doit dépasser l'empattement")
        check_keys(self.reserved, "reserved", required=(), optional=RESERVED_PARAMETERS)
        for key, value in self.reserved.items():
            check_number(f"reserved.{key}", value, ge=0)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Vehicle:
        """Build a vehicle from a mapping, refusing missing and unknown fields."""
        values = dict(_checked(cls, data, "véhicule"))
        for name, part in _PARTS.items():
            values[name] = part(**_checked(part, values[name], name))
        if values.get("chassis") is not None:
            values["chassis"] = Chassis(**_checked(Chassis, values["chassis"], "chassis"))
        if values.get("setup") is not None:
            values["setup"] = SetupRanges(**_checked(SetupRanges, values["setup"], "setup"))
        if values.get("body") is not None:
            values["body"] = Body(**_checked(Body, values["body"], "body"))
        values["reserved"] = dict(as_mapping(values.get("reserved", {}), "reserved"))
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        """Plain values, accepted back by :meth:`from_dict`."""
        data = dataclasses.asdict(self)
        for name in ("chassis", "setup", "body"):
            # Same content as before these sections existed: the identifiers are unchanged.
            if data[name] is None:
                del data[name]
        data["engine"]["power_curve"] = [list(point) for point in self.engine.power_curve]
        data["transmission"]["gear_ratios"] = list(self.transmission.gear_ratios)
        return data

    def identity(self) -> dict[str, Any]:
        """Parameters that may change a lap: the ones that enter the identifiers of the results."""
        return lap_parameters(self.to_dict())

    def with_setup(
        self,
        *,
        downforce_coefficient: float | None = None,
        final_drive_ratio: float | None = None,
        front_brake_fraction: float | None = None,
    ) -> Vehicle:
        """Copy with another setup, within the ranges of the car. Drag follows the downforce."""
        if self.setup is None:
            raise ConfigurationError(f"{self.id} : section « setup » absente")
        overrides: dict[str, float] = {}
        for name, value, path in (
            ("downforce_coefficient", downforce_coefficient, "aerodynamics"),
            ("final_drive_ratio", final_drive_ratio, "transmission"),
            ("front_brake_fraction", front_brake_fraction, "chassis"),
        ):
            if value is not None:
                low, high = getattr(self.setup, name)
                check_number(f"setup.{name}", value, ge=low, le=high)
                overrides[f"{path}.{name}"] = value
        if downforce_coefficient is not None:
            aero = self.aerodynamics
            overrides["aerodynamics.drag_coefficient"] = (
                aero.drag_coefficient
                + self.setup.induced_drag_factor
                * (downforce_coefficient**2 - aero.downforce_coefficient**2)
            )
        return self.with_overrides(overrides)

    def with_overrides(self, overrides: Mapping[str, Any]) -> Vehicle:
        """Copy of the vehicle with some parameters replaced, all checks included.

        Keys are dotted paths, for example ``{"tires.friction_coefficient": 1.3}``.
        """
        data = copy.deepcopy(self.to_dict())
        for path, value in overrides.items():
            *parents, leaf = path.split(".")
            target = data
            for parent in parents:
                target = target.get(parent, {})
                if not isinstance(target, dict):
                    raise ConfigurationError(f"paramètre inconnu : {path}")
            if leaf not in target and not (parents == ["reserved"] and leaf in RESERVED_PARAMETERS):
                raise ConfigurationError(f"paramètre inconnu : {path}")
            target[leaf] = value
        return Vehicle.from_dict(data)


def lap_parameters(parameters: Mapping[str, Any]) -> dict[str, Any]:
    """Parameters of a vehicle without its size, which does not change the lap of a lone car."""
    return {name: value for name, value in parameters.items() if name != "body"}


_PARTS: dict[str, type[Any]] = {
    "aerodynamics": Aerodynamics,
    "tires": Tires,
    "engine": Engine,
    "transmission": Transmission,
    "brakes": Brakes,
}


def _checked(cls: type[Any], data: object, where: str) -> dict[str, Any]:
    """Check the keys of ``data`` against the fields of ``cls`` and turn lists into tuples."""
    mapping = as_mapping(data, where)
    fields = dataclasses.fields(cls)
    optional = {
        f.name
        for f in fields
        if f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING
    }
    check_keys(mapping, where, required={f.name for f in fields} - optional, optional=optional)
    values = dict(mapping)
    if cls is Engine:
        values["power_curve"] = _pairs(values["power_curve"], "engine.power_curve")
    if cls is Transmission:
        values["gear_ratios"] = _tuple(values["gear_ratios"], "transmission.gear_ratios")
    if cls is SetupRanges:
        for name in ("downforce_coefficient", "final_drive_ratio", "front_brake_fraction"):
            values[name] = _tuple(values[name], f"setup.{name}")
    return values


def _tuple(value: object, where: str) -> tuple[Any, ...]:
    if not isinstance(value, list | tuple):
        raise ConfigurationError(f"{where} : liste attendue")
    return tuple(value)


def _pairs(value: object, where: str) -> tuple[tuple[Any, ...], ...]:
    pairs = tuple(_tuple(item, where) for item in _tuple(value, where))
    if any(len(pair) != 2 for pair in pairs):
        raise ConfigurationError(f"{where} : liste de couples attendue")
    return pairs
