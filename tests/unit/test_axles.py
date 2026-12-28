"""Model 2.0: loads, tyres and limits of each axle."""

import math

import numpy as np
import pytest
from scipy.optimize import brentq

from chrono import Environment, SimulationSettings, Vehicle, load_track, load_vehicle, simulate_lap
from chrono.core.errors import ConfigurationError
from chrono.physics import AxleDynamics, VehicleDynamics, create_dynamics
from chrono.simulation import solve_open_profile

GRAVITY = 9.80665
VEHICLES = ("club_sport", "touring_race", "prototype")


def neutral(vehicle: Vehicle) -> Vehicle:
    """Same car with every effect of the model 2.0 switched off."""
    assert vehicle.chassis is not None
    front = vehicle.chassis.front_weight_fraction
    return vehicle.with_overrides(
        {
            "transmission.driven_load_fraction": 1.0 - front,
            "chassis.center_of_gravity_height_m": 0.0,
            "chassis.tire_load_sensitivity": 0.0,
            "chassis.front_downforce_fraction": front,
            "chassis.front_brake_fraction": front,
            "chassis.front_drive_fraction": 0.0,
        }
    )


def changed(vehicle: str, **chassis: float) -> AxleDynamics:
    overrides = {f"chassis.{name}": value for name, value in chassis.items()}
    return AxleDynamics(load_vehicle(vehicle).with_overrides(overrides))


@pytest.fixture(params=VEHICLES)
def axles(request: pytest.FixtureRequest) -> AxleDynamics:
    return AxleDynamics(load_vehicle(request.param))


class TestEquivalence:
    """Without sensitivity, transfer nor imbalance, the model 2.0 is the model 1.0."""

    @pytest.mark.parametrize("name", VEHICLES)
    def test_same_limits(self, name: str) -> None:
        vehicle = neutral(load_vehicle(name))
        old, new = VehicleDynamics(vehicle), AxleDynamics(vehicle)
        assert new.top_speed_mps == pytest.approx(old.top_speed_mps, rel=1e-12)
        for speed in (3.0, 15.0, 35.0, 60.0):
            for curvature in (0.0, 0.002, -0.01, 0.06):
                u = speed * speed
                for limit in ("max_acceleration", "max_deceleration"):
                    expected = getattr(old, limit)(u, curvature)
                    assert getattr(new, limit)(u, curvature) == pytest.approx(expected, abs=1e-8)
        curvature = np.array([0.0, 1e-3, 5e-3, -0.02, 0.06])
        caps = [model.speed_caps(curvature, 1e4) for model in (old, new)]
        np.testing.assert_allclose(caps[1], caps[0], rtol=1e-12)

    @pytest.mark.parametrize("track", ["oval", "technical", "fast"])
    @pytest.mark.parametrize("name", VEHICLES)
    def test_same_lap(self, name: str, track: str) -> None:
        vehicle, layout = neutral(load_vehicle(name)), load_track(track)
        old, new = (
            simulate_lap(
                vehicle, layout, settings=SimulationSettings(step_m=1.0, physics_model=model)
            )
            for model in ("1.0.0", "2.0.0")
        )
        assert new.lap_time_s == pytest.approx(old.lap_time_s, rel=1e-9)
        np.testing.assert_allclose(new.profile.speed_mps, old.profile.speed_mps, atol=1e-6)


class TestLoads:
    @pytest.mark.parametrize("acceleration", [-20.0, -5.0, 0.0, 4.0, 12.0])
    @pytest.mark.parametrize("speed", [0.0, 30.0, 80.0])
    def test_total_load_is_conserved(
        self, axles: AxleDynamics, speed: float, acceleration: float
    ) -> None:
        loads = axles.axle_loads(speed**2, acceleration)
        assert sum(loads) == pytest.approx(axles.normal_load(speed**2), rel=1e-12)

    def test_static_and_moving_loads(self) -> None:
        """Club car: 980 kg, 48 % at the front, h = 0.45 m and L = 2.35 m."""
        dynamics = changed("club_sport", front_weight_fraction=0.48, wheelbase_m=2.35)
        weight = 980 * GRAVITY
        assert dynamics.axle_loads(0.0, 0.0) == pytest.approx((0.48 * weight, 0.52 * weight))
        moved = 980 * 8.0 * 0.45 / 2.35
        front, rear = dynamics.axle_loads(0.0, -8.0)
        assert front == pytest.approx(0.48 * weight + moved)
        assert rear == pytest.approx(0.52 * weight - moved)

    def test_a_car_cannot_lift_its_front_axle(self) -> None:
        """Wheelie limit: ``a = φ g L / h``, whatever the grip of the rear tyres."""
        vehicle = load_vehicle("prototype").with_overrides(
            {
                "tires.friction_coefficient": 3.0,
                "aerodynamics.downforce_coefficient": 0.0,
                "aerodynamics.drag_coefficient": 0.0,
                "chassis.front_weight_fraction": 0.3,
                "chassis.center_of_gravity_height_m": 0.9,
                "chassis.wheelbase_m": 1.8,
            }
        )
        dynamics = AxleDynamics(vehicle)
        limit = 0.3 * GRAVITY * 1.8 / 0.9
        assert dynamics.max_acceleration(100.0, 0.0) == pytest.approx(limit, rel=1e-8)
        assert dynamics.axle_loads(100.0, limit)[0] == pytest.approx(0.0, abs=1e-6)
        assert dynamics.grip_usage(100.0, 0.01, 1.1 * limit) == math.inf


class TestTires:
    def test_grip_follows_the_documented_law(self) -> None:
        dynamics = changed("touring_race", tire_load_sensitivity=0.2, tire_reference_load_n=3000.0)
        assert dynamics.axle_capacity(6000.0) == pytest.approx(1.42 * 6000)
        assert dynamics.axle_capacity(12000.0) == pytest.approx(1.42 * 2**-0.2 * 12000)
        # Below a quarter of the reference load, the coefficient is frozen.
        assert dynamics.axle_capacity(600.0) == pytest.approx(1.42 * 4**0.2 * 600)

    def test_force_is_continuous_and_grows_with_the_load(self, axles: AxleDynamics) -> None:
        loads = np.linspace(0.0, 40_000.0, 4001)
        force = np.array([axles.axle_capacity(load) for load in loads.tolist()])
        assert force[0] == 0.0
        assert (np.diff(force) > 0).all()
        coefficient = force[1:] / loads[1:]
        assert np.diff(force).max() <= coefficient.max() * 10.0 * (1 + 1e-9), "no jump"
        assert (np.diff(coefficient) <= 1e-12).all()
        assert coefficient.min() > 0

    def test_admissible_states_are_convex(self, axles: AxleDynamics) -> None:
        """The scalar search of the solver relies on this property below the lateral limit."""
        random = np.random.default_rng(1)
        speeds, rates = random.uniform(1, 80, (400, 2)) ** 2, random.uniform(-40, 15, (400, 2))
        for (u0, u1), (a0, a1), k in zip(
            speeds.tolist(), rates.tolist(), random.uniform(0, 0.02, 400).tolist(), strict=True
        ):
            if axles.lateral_usage(max(u0, u1), k) > 1:
                continue
            for excess in (axles.drive_excess, axles.brake_excess):
                ends = max(excess(u0, k, a0), excess(u1, k, a1))
                if ends <= 0:
                    assert excess(0.5 * (u0 + u1), k, 0.5 * (a0 + a1)) <= 1e-9


class TestLimits:
    def test_limits_lie_on_an_ellipse_or_on_the_equipment(self, axles: AxleDynamics) -> None:
        for speed in (10.0, 25.0, 50.0):
            for share in (0.0, 0.4, 0.9):
                u = speed**2
                kappa = share * float(brentq(lambda k, u=u: axles.lateral_usage(u, k) - 1, 0, 1))
                drive = axles.max_acceleration(u, kappa)
                engine = axles.powertrain.force(speed)
                force = axles.longitudinal_force(u, drive)
                assert force == pytest.approx(engine) or axles.grip_usage(
                    u, kappa, drive
                ) == pytest.approx(1.0, abs=1e-8)
                brake = -axles.max_deceleration(u, kappa)
                force = -axles.longitudinal_force(u, brake)
                assert force == pytest.approx(axles.brake_force_n) or axles.grip_usage(
                    u, kappa, brake
                ) == pytest.approx(1.0, abs=1e-8)

    def test_speed_caps_are_the_roots_of_the_lateral_usage(self, axles: AxleDynamics) -> None:
        curvature = np.array([0.0, 1e-9, 1e-3, 4e-3, -1e-2, 0.03, 0.1])
        ceiling = axles.top_speed_mps**2
        for kappa, cap in zip(
            curvature.tolist(), axles.speed_caps(curvature, ceiling).tolist(), strict=True
        ):
            if cap < ceiling:
                assert axles.lateral_usage(cap, kappa) == pytest.approx(1.0, abs=1e-9)
            else:
                assert axles.lateral_usage(ceiling, kappa) <= 1.0
        assert axles.cornering_limit(0.0) == math.inf

    def test_nothing_but_coasting_is_left_beyond_the_lateral_limit(
        self, axles: AxleDynamics
    ) -> None:
        coasting = -axles.resistance(900.0) / axles.mass_kg
        assert axles.max_acceleration(900.0, 0.1) == pytest.approx(coasting)
        assert -axles.max_deceleration(900.0, 0.1) == pytest.approx(coasting)

    def test_clipping_gives_the_closest_possible_acceleration(self, axles: AxleDynamics) -> None:
        u, kappa = 400.0, 0.01
        best, worst = axles.max_acceleration(u, kappa), -axles.max_deceleration(u, kappa)
        assert axles.clip_acceleration(u, kappa, 100.0) == best
        assert axles.clip_acceleration(u, kappa, -100.0) == worst
        assert axles.clip_acceleration(u, kappa, 0.5 * worst) == 0.5 * worst

    def test_layout_of_the_driven_wheels(self) -> None:
        """On a slippery road, transfer helps rear-wheel drive and hurts front-wheel drive."""

        def launch(share: float, **chassis: float) -> float:
            vehicle = changed("touring_race", front_drive_fraction=share, **chassis).vehicle
            return AxleDynamics(vehicle, Environment(grip_multiplier=0.6)).max_acceleration(25, 0)

        front, rear, both = launch(1.0), launch(0.0), launch(0.4)
        assert front < rear < both
        assert launch(1.0, center_of_gravity_height_m=0.0) > front
        assert launch(0.0, center_of_gravity_height_m=0.0) < rear

    def test_brake_balance_has_an_optimum(self) -> None:
        """The best balance loads both axles alike; each side of it wastes the grip of one."""
        shares = np.linspace(0.3, 0.9, 61)
        values = [
            changed("club_sport", front_brake_fraction=share).max_deceleration(400.0, 0.0)
            for share in shares.tolist()
        ]
        best = int(np.argmax(values))
        assert 0 < best < len(shares) - 1
        assert (np.diff(values[: best + 1]) > 0).all()
        assert (np.diff(values[best:]) < 0).all()
        dynamics = changed("club_sport", front_brake_fraction=float(shares[best]))
        usages = dynamics.axle_usages(400.0, 0.0, -values[best])
        assert usages == pytest.approx((1.0, 1.0), abs=0.05)

    def test_standing_start(self) -> None:
        dynamics = AxleDynamics(load_vehicle("club_sport"))
        profile = solve_open_profile(dynamics, np.zeros(1001), 0.5, initial_speed_mps=0.0)
        assert (np.diff(profile.speed_mps) > 0).all()
        index = int(np.searchsorted(profile.speed_mps, 100 / 3.6))
        assert 5 < profile.duration_s[:index].sum() < 8


class TestSelection:
    def test_the_chassis_selects_the_model(self) -> None:
        vehicle = load_vehicle("prototype")
        data = vehicle.to_dict()
        del data["chassis"]
        assert create_dynamics(vehicle).model_version == "2.0.0"
        assert create_dynamics(vehicle, model="1.0.0").model_version == "1.0.0"
        assert create_dynamics(Vehicle.from_dict(data)).model_version == "1.0.0"
        with pytest.raises(ConfigurationError, match="chassis"):
            create_dynamics(Vehicle.from_dict(data), model="2.0.0")
        with pytest.raises(ConfigurationError, match="inconnu"):
            create_dynamics(vehicle, model="3.0.0")

    def test_reserved_parameters_never_change_a_lap(self) -> None:
        """A file of the first version could store them: its results must not move."""
        data = load_vehicle("club_sport").to_dict()
        del data["chassis"]
        plain = Vehicle.from_dict(data)
        stored = plain.with_overrides(
            {"reserved.center_of_gravity_height_m": 0.5, "reserved.tire_load_sensitivity": 0.2}
        )
        track, settings = load_track("oval"), SimulationSettings(step_m=2.0)
        laps = [simulate_lap(car, track, settings=settings) for car in (plain, stored)]
        assert laps[0].lap_time_s == laps[1].lap_time_s
        assert {lap.physics_model_version for lap in laps} == {"1.0.0"}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("wheelbase_m", 0.0),
        ("center_of_gravity_height_m", -0.1),
        ("center_of_gravity_height_m", 2.0),
        ("front_weight_fraction", 0.0),
        ("front_brake_fraction", 1.0),
        ("front_drive_fraction", 1.1),
        ("tire_load_sensitivity", -0.1),
        ("tire_load_sensitivity", 0.6),
        ("tire_reference_load_n", 0.0),
        ("tire_reference_load_n", math.nan),
    ],
)
def test_invalid_chassis_is_refused(name: str, value: float) -> None:
    with pytest.raises(ConfigurationError, match=name):
        load_vehicle("prototype").with_overrides({f"chassis.{name}": value})
