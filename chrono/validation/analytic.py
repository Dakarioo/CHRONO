"""Comparison of the engine with problems whose solution is known in closed form.

Every expected value is derived by hand from the equations of motion and only uses the parameters of
the test vehicle. None of them calls the physics or the solver of the engine.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from chrono.physics import VehicleDynamics
from chrono.simulation.speed_profile import solve_closed_profile, solve_open_profile
from chrono.tracks.geometry import SplineCenterline
from chrono.tracks.loader import load_track
from chrono.vehicles.model import Vehicle

GRAVITY = 9.80665
AIR_DENSITY = 1.225

MASS = 1000.0
FRICTION = 1.2
LONGITUDINAL_RATIO = 1.1
DRIVEN = 0.6
POWER_W = 300e3
DRAG_AREA = 0.8
DOWNFORCE_AREA = 2.0
ROLLING = 0.015


@dataclass(frozen=True, slots=True)
class AnalyticCheck:
    """Result of one comparison."""

    name: str
    quantity: str
    expected: float
    computed: float
    #: Largest accepted relative error.
    tolerance: float

    @property
    def relative_error(self) -> float:
        return abs(self.computed / self.expected - 1.0)

    @property
    def passed(self) -> bool:
        return self.relative_error <= self.tolerance


def reference_vehicle(
    *, resistances: bool = True, downforce: bool = True, friction: float = FRICTION
) -> Vehicle:
    """Vehicle with round numbers and an engine of constant power from 1000 to 10000 rpm."""
    return Vehicle.from_dict(
        {
            "id": "reference",
            "name": "Référence analytique",
            "mass_kg": MASS,
            "wheel_radius_m": 0.3,
            "aerodynamics": {
                "drag_coefficient": DRAG_AREA if resistances else 0.0,
                "frontal_area_m2": 1.0,
                "downforce_coefficient": DOWNFORCE_AREA if downforce else 0.0,
            },
            "tires": {
                "friction_coefficient": friction,
                "longitudinal_friction_ratio": LONGITUDINAL_RATIO,
                "rolling_resistance_coefficient": ROLLING if resistances else 0.0,
            },
            "engine": {"max_power_kw": POWER_W / 1e3, "power_curve": [[1000, 1.0], [10000, 1.0]]},
            "transmission": {
                "efficiency": 1.0,
                "gear_ratios": [10.0, 2.0],
                "final_drive_ratio": 1.0,
                "driven_load_fraction": DRIVEN,
            },
            "brakes": {"max_force_n": 200e3},
        }
    )


def _circle_speed(vehicle: Vehicle, radius: float, step: float) -> float:
    count = round(2.0 * math.pi * radius / step)
    profile = solve_closed_profile(
        VehicleDynamics(vehicle), np.full(count, 1.0 / radius), 2.0 * math.pi * radius / count
    )
    return 2.0 * math.pi * radius / profile.total_time_s


def circle_without_forces(step: float) -> AnalyticCheck:
    """``v² = μ g R``: only the lateral grip limits the speed."""
    radius = 50.0
    vehicle = reference_vehicle(resistances=False, downforce=False)
    return AnalyticCheck(
        "Cercle, adhérence seule",
        "vitesse (m/s)",
        math.sqrt(FRICTION * GRAVITY * radius),
        _circle_speed(vehicle, radius, step),
        1e-9,
    )


def circle_with_downforce(step: float) -> AnalyticCheck:
    """``m v²/R = μ (m g + k v²)``."""
    radius = 80.0
    k = 0.5 * AIR_DENSITY * DOWNFORCE_AREA
    expected = math.sqrt(FRICTION * MASS * GRAVITY / (MASS / radius - FRICTION * k))
    vehicle = reference_vehicle(resistances=False)
    return AnalyticCheck(
        "Cercle avec appui aérodynamique",
        "vitesse (m/s)",
        expected,
        _circle_speed(vehicle, radius, step),
        1e-9,
    )


def circle_with_resistances(step: float) -> AnalyticCheck:
    """Steady speed at which the grip left by the ellipse just balances the resistances.

    With ``N = W + k u``, ``(f μx)² (N² - (m u / (R μ))²) = (c u + r N)²`` is quadratic in ``u``.
    """
    radius = 80.0
    weight = MASS * GRAVITY
    k = 0.5 * AIR_DENSITY * DOWNFORCE_AREA
    c = 0.5 * AIR_DENSITY * DRAG_AREA + ROLLING * k
    f2 = (DRIVEN * FRICTION * LONGITUDINAL_RATIO) ** 2
    roots = np.roots(
        [
            f2 * (k**2 - (MASS / (radius * FRICTION)) ** 2) - c**2,
            2.0 * (f2 * weight * k - ROLLING * weight * c),
            weight**2 * (f2 - ROLLING**2),
        ]
    )
    return AnalyticCheck(
        "Cercle, équilibre avec les résistances",
        "vitesse (m/s)",
        math.sqrt(max(roots.real)),
        _circle_speed(reference_vehicle(), radius, step),
        1e-6,
    )


def launch_at_constant_grip(step: float) -> AnalyticCheck:
    """From rest with a constant force: ``t = sqrt(2 s / a)`` with ``a = f μx g``."""
    distance = 40.0
    acceleration = DRIVEN * FRICTION * LONGITUDINAL_RATIO * GRAVITY
    count = round(distance / step)
    profile = solve_open_profile(
        VehicleDynamics(reference_vehicle(resistances=False, downforce=False)),
        np.zeros(count + 1),
        distance / count,
        initial_speed_mps=0.0,
    )
    return AnalyticCheck(
        "Départ arrêté à adhérence constante",
        "durée sur 40 m (s)",
        math.sqrt(2.0 * distance / acceleration),
        profile.total_time_s,
        1e-9,
    )


def acceleration_at_constant_power(step: float) -> AnalyticCheck:
    """``m v² dv/ds = P`` gives ``v³ = v0³ + 3 P s / m``."""
    distance, start = 500.0, 50.0
    count = round(distance / step)
    profile = solve_open_profile(
        VehicleDynamics(reference_vehicle(resistances=False, downforce=False)),
        np.zeros(count + 1),
        distance / count,
        initial_speed_mps=start,
    )
    return AnalyticCheck(
        "Accélération à puissance constante",
        "vitesse après 500 m (m/s)",
        (start**3 + 3.0 * POWER_W * distance / MASS) ** (1.0 / 3.0),
        float(profile.speed_mps[-1]),
        2e-4,
    )


def top_speed(step: float) -> AnalyticCheck:  # noqa: ARG001 - independent of the mesh
    """``P = (c v² + r W) v``, a cubic equation."""
    k = 0.5 * AIR_DENSITY * DOWNFORCE_AREA
    c = 0.5 * AIR_DENSITY * DRAG_AREA + ROLLING * k
    roots = np.roots([c, 0.0, ROLLING * MASS * GRAVITY, -POWER_W])
    expected = float(next(root.real for root in roots if abs(root.imag) < 1e-9))
    return AnalyticCheck(
        "Vitesse de pointe",
        "vitesse (m/s)",
        expected,
        VehicleDynamics(reference_vehicle()).top_speed_mps,
        1e-9,
    )


def braking_distance(step: float) -> AnalyticCheck:
    """``du/ds = -2 (A + B u)`` gives ``s = ln((A + B u0) / (A + B u1)) / (2 B)``."""
    distance, final = 100.0, 20.0
    k = 0.5 * AIR_DENSITY * DOWNFORCE_AREA
    grip = FRICTION * LONGITUDINAL_RATIO + ROLLING
    a = grip * GRAVITY
    b = (grip * k + 0.5 * AIR_DENSITY * DRAG_AREA) / MASS
    count = round(distance / step)
    profile = solve_open_profile(
        VehicleDynamics(reference_vehicle()),
        np.zeros(count + 1),
        distance / count,
        final_speed_mps=final,
    )
    u0 = float(profile.speed_mps[0]) ** 2
    return AnalyticCheck(
        "Freinage avec traînée et appui",
        "distance jusqu'à 20 m/s (m)",
        math.log((a + b * u0) / (a + b * final**2)) / (2.0 * b),
        distance,
        2e-3,
    )


def oval_length(step: float) -> AnalyticCheck:
    """Two straights and two half turns whose clothoids add half of their length each."""
    mesh = load_track("oval").mesh(step)
    polygon = np.hypot(
        np.diff(mesh.x_m, append=mesh.x_m[:1]), np.diff(mesh.y_m, append=mesh.y_m[:1])
    )
    return AnalyticCheck(
        "Longueur de l'ovale (polygone des nœuds)",
        "longueur (m)",
        2.0 * 450.0 + 2.0 * (math.pi * 110.0 + 40.0),
        float(polygon.sum()),
        1e-5,
    )


def spline_circle(step: float) -> AnalyticCheck:
    """Reference points on a circle must give back its curvature."""
    radius, count = 100.0, 60
    angle = 2.0 * math.pi * np.arange(count) / count
    line = SplineCenterline(radius * np.column_stack([np.cos(angle), np.sin(angle)]))
    distance = np.arange(0.0, line.length_m, step)
    curvature = line.evaluate(distance).curvature
    worst = curvature[np.abs(curvature * radius - 1.0).argmax()]
    return AnalyticCheck(
        "Spline sur 60 points d'un cercle",
        "courbure la plus éloignée (1/m)",
        1.0 / radius,
        float(worst),
        2e-3,
    )


CHECKS: tuple[Callable[[float], AnalyticCheck], ...] = (
    circle_without_forces,
    circle_with_downforce,
    circle_with_resistances,
    launch_at_constant_grip,
    acceleration_at_constant_power,
    top_speed,
    braking_distance,
    oval_length,
    spline_circle,
)


def run_analytic_checks(step_m: float = 0.5) -> list[AnalyticCheck]:
    """Run every comparison with the given mesh step."""
    return [check(step_m) for check in CHECKS]
