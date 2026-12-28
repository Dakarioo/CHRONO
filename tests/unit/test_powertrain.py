import math

import numpy as np
import pytest

from chrono import load_vehicle
from chrono.core.errors import ConfigurationError
from chrono.physics import WheelPowerEnvelope


@pytest.mark.parametrize("name", ["club_sport", "touring_race", "prototype"])
def test_envelope_is_the_best_gear_computed_by_brute_force(name: str) -> None:
    vehicle = load_vehicle(name)
    envelope = WheelPowerEnvelope(vehicle)
    rpm, fraction = np.array(vehicle.engine.power_curve).T
    # Irregular values, so that none falls exactly on a gear change.
    speeds = np.linspace(0.123, envelope.maximum_speed_mps - 0.0456, 3001)
    best = np.zeros_like(speeds)
    for index, ratio in enumerate(vehicle.transmission.gear_ratios):
        engine_speed = (
            speeds / vehicle.wheel_radius_m * ratio * vehicle.transmission.final_drive_ratio
        ) * (60 / (2 * math.pi))
        power = np.interp(engine_speed, rpm, fraction, right=0.0)
        if index == 0:  # Slipping clutch: constant torque, so power proportional to the speed.
            power = np.where(engine_speed < rpm[0], fraction[0] * engine_speed / rpm[0], power)
        else:
            power = np.where(engine_speed < rpm[0], 0.0, power)
        best = np.maximum(best, power)
    expected = best * vehicle.engine.max_power_kw * 1e3 * vehicle.transmission.efficiency / speeds
    computed = [envelope.force(speed) for speed in speeds.tolist()]
    np.testing.assert_allclose(computed, expected, rtol=1e-10)


def test_force_is_finite_at_rest_and_zero_beyond_the_limiter() -> None:
    envelope = WheelPowerEnvelope(load_vehicle("club_sport"))
    assert math.isfinite(envelope.force(0.0))
    assert envelope.force(0.0) == envelope.force(1.0) > 0
    assert envelope.force(envelope.maximum_speed_mps * 1.001) == 0.0


def test_gears_are_used_in_order_and_within_the_rev_range() -> None:
    vehicle = load_vehicle("prototype")
    envelope = WheelPowerEnvelope(vehicle)
    speeds = np.linspace(0, envelope.maximum_speed_mps, 2000).tolist()
    gears = [envelope.gear(speed) for speed in speeds]
    assert gears == sorted(gears)
    assert set(gears) == set(range(1, 8))
    revs = [envelope.engine_rpm(speed) for speed in speeds]
    assert min(revs) >= 3500 - 1e-9
    assert max(revs) <= 9000 + 1e-9


def test_a_gap_between_gears_is_refused() -> None:
    vehicle = load_vehicle("prototype").with_overrides({"transmission.gear_ratios": [9.0, 1.0]})
    with pytest.raises(ConfigurationError, match="aucun rapport"):
        WheelPowerEnvelope(vehicle)
