from __future__ import annotations

import csv
import dataclasses
import json

import pytest

from chrono import SimulationSettings, load_track, load_vehicle, simulate_lap
from chrono.core.errors import ConfigurationError
from chrono.optimization import SetupResult, optimize_setup
from chrono.optimization.setup import current_setup
from chrono.vehicles import SetupRanges, Vehicle


@pytest.fixture(scope="module")
def tuned() -> SetupResult:
    return optimize_setup(load_vehicle("touring_race"), load_track("oval"), search_step_m=4.0)


def test_drag_follows_the_downforce_along_the_polar() -> None:
    vehicle = load_vehicle("prototype")
    aero, ranges = vehicle.aerodynamics, vehicle.setup
    assert ranges is not None
    for value in ranges.downforce_coefficient:
        changed = vehicle.with_setup(downforce_coefficient=value).aerodynamics
        expected = aero.drag_coefficient + ranges.induced_drag_factor * (
            value**2 - aero.downforce_coefficient**2
        )
        assert changed.downforce_coefficient == value
        assert changed.drag_coefficient == pytest.approx(expected, rel=1e-12)


def test_a_setup_does_not_depend_on_the_previous_one() -> None:
    vehicle = load_vehicle("prototype")
    detour = vehicle.with_setup(downforce_coefficient=1.7).with_setup(downforce_coefficient=2.6)
    direct = vehicle.with_setup(downforce_coefficient=2.6)
    assert detour.aerodynamics.drag_coefficient == pytest.approx(
        direct.aerodynamics.drag_coefficient, rel=1e-12
    )


@pytest.mark.parametrize("vehicle_id", ["club_sport", "touring_race", "prototype"])
def test_bundled_setups_lie_within_their_ranges(vehicle_id: str) -> None:
    vehicle = load_vehicle(vehicle_id)
    same = vehicle.with_setup(**current_setup(vehicle, "2.0.0"))
    assert same == vehicle
    assert Vehicle.from_dict(json.loads(json.dumps(vehicle.to_dict()))) == vehicle


@pytest.mark.parametrize(
    "setup",
    [{"downforce_coefficient": 5.0}, {"final_drive_ratio": 1.0}, {"front_brake_fraction": 0.99}],
)
def test_a_setup_outside_the_ranges_is_refused(setup: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError, match=next(iter(setup))):
        load_vehicle("club_sport").with_setup(**setup)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("final_drive_ratio", 4.0),
        ("final_drive_ratio", [3.0]),
        ("final_drive_ratio", [5.0, 3.0]),
        ("front_brake_fraction", [0.5, 1.5]),
        ("induced_drag_factor", -0.1),
    ],
)
def test_invalid_ranges_are_refused(name: str, value: object) -> None:
    data = load_vehicle("club_sport").to_dict()
    data["setup"] = {**data["setup"], name: value}
    with pytest.raises(ConfigurationError, match=name):
        Vehicle.from_dict(data)


def test_the_search_needs_ranges() -> None:
    vehicle = dataclasses.replace(load_vehicle("club_sport"), setup=None)
    assert "setup" not in vehicle.to_dict()
    with pytest.raises(ConfigurationError, match="setup"):
        optimize_setup(vehicle, load_track("oval"))
    with pytest.raises(ConfigurationError, match="setup"):
        vehicle.with_setup(final_drive_ratio=4.0)


def test_the_gain_is_the_one_of_a_new_simulation(tuned: SetupResult) -> None:
    initial = load_vehicle("touring_race")
    before = simulate_lap(initial, load_track("oval")).lap_time_s
    after = simulate_lap(initial.with_setup(**tuned.setup), load_track("oval")).lap_time_s
    assert after < before
    assert tuned.reference.lap_time_s == before
    assert tuned.lap.lap_time_s == after
    assert tuned.gain_s == before - after
    # The gain does not come from the mesh.
    assert tuned.confirmation_s[0] - tuned.confirmation_s[1] == pytest.approx(
        tuned.gain_s, abs=5e-3
    )


def test_the_best_setup_beats_its_neighbours(tuned: SetupResult) -> None:
    best = tuned.history[-1]
    assert list(tuned.history) == sorted(tuned.history, reverse=True)
    assert all(point.lap_time_s >= best - 2e-3 for point in tuned.sensitivity)
    assert {point.parameter for point in tuned.sensitivity} == set(tuned.setup)


def test_a_limit_reached_is_reported(tuned: SetupResult) -> None:
    assert any("downforce_coefficient en limite de plage" in text for text in tuned.warnings)


def test_a_setup_that_cannot_change_is_kept() -> None:
    vehicle = load_vehicle("club_sport")
    fixed = {name: (value, value) for name, value in current_setup(vehicle, "2.0.0").items()}
    frozen = dataclasses.replace(vehicle, setup=SetupRanges(induced_drag_factor=0.1, **fixed))
    result = optimize_setup(frozen, load_track("oval"), search_step_m=5.0, max_evaluations=20)
    assert result.gain_s == 0
    assert result.setup == result.initial
    assert result.vehicle == frozen
    assert any("conservé" in text for text in result.warnings)


def test_the_brake_balance_is_left_out_without_axles() -> None:
    result = optimize_setup(
        load_vehicle("club_sport"),
        load_track("oval"),
        settings=SimulationSettings(physics_model="1.0.0"),
        search_step_m=5.0,
        max_evaluations=30,
    )
    assert set(result.setup) == {"downforce_coefficient", "final_drive_ratio"}
    assert result.lap.physics_model_version == "1.0.0"
    assert result.evaluations <= 30


def test_setup_export(tuned: SetupResult, tmp_path) -> None:  # type: ignore[no-untyped-def]
    tuned.export(tmp_path)
    data = json.loads((tmp_path / "setup.json").read_text(encoding="utf-8"))
    assert data["format"] == "chrono-setup"
    assert data["result"]["global_optimum"] is False
    assert data["setup"] == tuned.setup
    vehicle = json.loads((tmp_path / "vehicle.json").read_text(encoding="utf-8"))
    assert Vehicle.from_dict(vehicle) == tuned.vehicle
    with (tmp_path / "sensitivity.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len(tuned.sensitivity)
    assert float(rows[0]["lap_time_s"]) == tuned.sensitivity[0].lap_time_s
