import dataclasses
import json
import math
from pathlib import Path

import pytest

from chrono import Vehicle, list_vehicles, load_vehicle
from chrono.core.errors import ConfigurationError


def test_the_three_vehicles_are_distinct() -> None:
    assert list_vehicles() == ["club_sport", "prototype", "touring_race"]
    vehicles = [load_vehicle(name) for name in list_vehicles()]
    assert [vehicle.id for vehicle in vehicles] == list_vehicles()
    ratios = [vehicle.engine.max_power_kw / vehicle.mass_kg for vehicle in vehicles]
    assert len(set(ratios)) == 3
    assert all("ficti" in vehicle.description for vehicle in vehicles)


@pytest.mark.parametrize("name", ["club_sport", "touring_race", "prototype"])
def test_a_vehicle_survives_a_json_round_trip(name: str, tmp_path: Path) -> None:
    vehicle = load_vehicle(name)
    path = tmp_path / "copy.json"
    path.write_text(json.dumps(vehicle.to_dict()), encoding="utf-8")
    assert load_vehicle(path) == vehicle


def test_a_vehicle_cannot_be_modified_in_place() -> None:
    vehicle = load_vehicle("prototype")
    with pytest.raises(dataclasses.FrozenInstanceError):
        vehicle.mass_kg = 1.0  # type: ignore[misc]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("mass_kg", 0),
        ("mass_kg", -900.0),
        ("mass_kg", math.nan),
        ("mass_kg", math.inf),
        ("mass_kg", "900"),
        ("mass_kg", True),
        ("mass_kg", None),
        ("id", "Not An Id"),
        ("id", "../escape"),
        ("name", 12),
        ("tires.friction_coefficient", 0),
        ("aerodynamics.downforce_coefficient", -0.1),
        ("transmission.efficiency", 1.01),
        ("transmission.driven_load_fraction", 0),
        ("transmission.gear_ratios", []),
        ("transmission.gear_ratios", [1.0, 2.0]),
        ("transmission.gear_ratios", 3.0),
        ("engine.power_curve", [[1000, 1.0]]),
        ("engine.power_curve", [[2000, 0.5], [1000, 1.0]]),
        ("engine.power_curve", [[1000, 0.5], [2000, 0.9]]),
        ("engine.power_curve", [[1000, 0.5, 1], [2000, 1.0, 1]]),
        ("reserved.wheelbase_m", -1),
    ],
)
def test_invalid_values_are_refused(path: str, value: object) -> None:
    with pytest.raises(ConfigurationError):
        load_vehicle("prototype").with_overrides({path: value})


@pytest.mark.parametrize(
    "path", ["mass", "tires.grip", "engine.turbo.pressure", "mass_kg.x", "reserved.magic"]
)
def test_overriding_an_unknown_parameter_is_an_error(path: str) -> None:
    with pytest.raises(ConfigurationError):
        load_vehicle("prototype").with_overrides({path: 1.0})


def test_missing_and_unknown_fields_are_named() -> None:
    data = load_vehicle("prototype").to_dict()
    with pytest.raises(ConfigurationError, match="champ inconnu : colour"):
        Vehicle.from_dict(data | {"colour": "red"})
    del data["tires"]["friction_coefficient"]
    with pytest.raises(ConfigurationError, match=r"tires .*friction_coefficient"):
        Vehicle.from_dict(data)


def test_overrides_leave_the_original_untouched() -> None:
    vehicle = load_vehicle("prototype")
    lighter = vehicle.with_overrides({"mass_kg": 800.0, "reserved.tire_load_sensitivity": 0.1})
    assert (vehicle.mass_kg, lighter.mass_kg) == (950.0, 800.0)
    assert lighter.tires == vehicle.tires
    assert "tire_load_sensitivity" not in vehicle.reserved


def test_the_size_of_a_vehicle_changes_nothing_but_its_size() -> None:
    vehicle = load_vehicle("touring_race")
    assert vehicle.body is not None and vehicle.chassis is not None
    assert vehicle.body.width_m < vehicle.chassis.wheelbase_m < vehicle.body.length_m
    without = dataclasses.replace(vehicle, body=None)
    assert "body" not in without.to_dict()
    assert Vehicle.from_dict(without.to_dict()) == without
    assert vehicle.identity() == without.identity() == without.to_dict()
    longer = vehicle.with_overrides({"body.length_m": 5.0})
    assert longer.body is not None and longer.body.length_m == 5.0


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("body.length_m", 0),
        ("body.length_m", 2.0),
        ("body.width_m", -1),
        ("body.width_m", 6),
        ("body.height_m", 1),
    ],
)
def test_impossible_sizes_are_refused(path: str, value: float) -> None:
    with pytest.raises(ConfigurationError, match="body"):
        load_vehicle("touring_race").with_overrides({path: value})
