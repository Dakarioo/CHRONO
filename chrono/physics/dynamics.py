"""Forces on a point-mass vehicle and the acceleration limits that follow.

Most functions take ``u``, the square of the speed (m²/s²). The equation of motion along the path is
linear in ``u`` (``du/ds = 2 a``) and the aerodynamic forces are proportional to it.

The functions are scalar on purpose: the solver calls them one node at a time, where plain floats
are much faster than arrays. The telemetry uses the same functions, so each formula exists once.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq

from chrono.core.errors import ConfigurationError, SolverError
from chrono.physics.environment import Environment
from chrono.physics.powertrain import WheelPowerEnvelope
from chrono.vehicles.model import Vehicle


class VehicleDynamics:
    """Physical limits of one vehicle in one environment: model 1.0, a single contact patch.

    The solver and the drivers only rely on ``drive_excess``, ``brake_excess``, ``speed_caps`` and
    the forces, which the model 2.0 redefines axle by axle (see :mod:`chrono.physics.axles`).
    """

    model_version = "1.0.0"

    def __init__(self, vehicle: Vehicle, environment: Environment | None = None) -> None:
        environment = environment or Environment()
        aero, tires = vehicle.aerodynamics, vehicle.tires
        dynamic_area = 0.5 * environment.air_density_kgpm3 * aero.frontal_area_m2
        self.vehicle = vehicle
        self.environment = environment
        self.powertrain = WheelPowerEnvelope(vehicle)
        self.mass_kg = vehicle.mass_kg
        self.weight_n = vehicle.mass_kg * environment.gravity_mps2
        #: Aerodynamic forces divided by the square of the speed (kg/m).
        self.drag_factor = dynamic_area * aero.drag_coefficient
        self.downforce_factor = dynamic_area * aero.downforce_coefficient
        self.rolling_coefficient = tires.rolling_resistance_coefficient
        self.lateral_friction = tires.friction_coefficient * environment.grip_multiplier
        self.longitudinal_friction = self.lateral_friction * tires.longitudinal_friction_ratio
        self.driven_load_fraction = vehicle.transmission.driven_load_fraction
        self.brake_force_n = vehicle.brakes.max_force_n
        self.top_speed_mps = self._top_speed()

    # Forces -----------------------------------------------------------------------------------

    def normal_load(self, u: float) -> float:
        """Vertical load on the tyres (N): weight and downforce."""
        return self.weight_n + self.downforce_factor * u

    def rolling_resistance(self, u: float) -> float:
        """Rolling resistance (N), proportional to the vertical load."""
        return self.rolling_coefficient * self.normal_load(u)

    def resistance(self, u: float) -> float:
        """Drag and rolling resistance (N)."""
        return self.drag_factor * u + self.rolling_coefficient * self.normal_load(u)

    def lateral_usage(self, u: float, curvature: float) -> float:
        """Lateral force demand divided by the lateral grip. Above 1, the car cannot follow."""
        return self.mass_kg * u * abs(curvature) / (self.lateral_friction * self.normal_load(u))

    def longitudinal_grip(self, u: float, curvature: float) -> float:
        """Longitudinal force (N) that the tyres still offer: the friction ellipse."""
        usage = self.lateral_usage(u, curvature)
        if usage >= 1.0:
            return 0.0
        return self.longitudinal_friction * self.normal_load(u) * math.sqrt(1.0 - usage * usage)

    def traction_limit(self, u: float, curvature: float) -> float:
        """Largest driving force (N) that the driven wheels can transmit."""
        return self.driven_load_fraction * self.longitudinal_grip(u, curvature)

    def braking_limit(self, u: float, curvature: float) -> float:
        """Largest braking force (N): the braking system or the grip, whichever is lower."""
        return min(self.brake_force_n, self.longitudinal_grip(u, curvature))

    def longitudinal_force(self, u: float, acceleration: float) -> float:
        """Force (N) that the tyres must transmit to obtain this acceleration, brakes negative."""
        return self.mass_kg * acceleration + self.resistance(u)

    def grip_usage(self, u: float, curvature: float, acceleration: float) -> float:
        """Position inside the friction ellipse: 0 without effort, 1 on the ellipse.

        Only the driven wheels transmit a driving force, which reduces its limit accordingly.
        """
        force = self.longitudinal_force(u, acceleration)
        capacity = self.longitudinal_friction * self.normal_load(u)
        if force > 0:
            capacity *= self.driven_load_fraction
        return math.hypot(force / capacity, self.lateral_usage(u, curvature))

    def axle_loads(self, u: float, acceleration: float) -> tuple[float, float]:  # noqa: ARG002
        """Vertical loads (N) of the front and rear axles; unknown to this model."""
        return math.nan, math.nan

    def axle_usages(
        self,
        u: float,  # noqa: ARG002
        curvature: float,  # noqa: ARG002
        acceleration: float,  # noqa: ARG002
    ) -> tuple[float, float]:
        """Position of each axle inside its friction ellipse; unknown to this model."""
        return math.nan, math.nan

    # Limits -----------------------------------------------------------------------------------

    def max_acceleration(self, u: float, curvature: float) -> float:
        """Largest longitudinal acceleration (m/s²). Negative if the resistances prevail."""
        drive = min(self.powertrain.force(math.sqrt(u)), self.traction_limit(u, curvature))
        return (drive - self.resistance(u)) / self.mass_kg

    def max_deceleration(self, u: float, curvature: float) -> float:
        """Largest deceleration (m/s², positive): brakes helped by the resistances."""
        return (self.braking_limit(u, curvature) + self.resistance(u)) / self.mass_kg

    def drive_excess(self, u: float, curvature: float, acceleration: float) -> float:
        """Excess (m/s²) over what the engine and the tyres allow; not positive when admissible."""
        return acceleration - self.max_acceleration(u, curvature)

    def brake_excess(self, u: float, curvature: float, acceleration: float) -> float:
        """Excess (m/s²) over what the brakes and the tyres allow; not positive when admissible."""
        return -acceleration - self.max_deceleration(u, curvature)

    def clip_acceleration(self, u: float, curvature: float, wanted: float) -> float:
        """Closest acceleration to ``wanted`` that the car can produce."""
        if self.drive_excess(u, curvature, wanted) > 0.0:
            return self.max_acceleration(u, curvature)
        if self.brake_excess(u, curvature, wanted) > 0.0:
            return -self.max_deceleration(u, curvature)
        return wanted

    def speed_caps(self, curvature: NDArray[np.float64], ceiling: float) -> NDArray[np.float64]:
        """Largest ``u`` allowed by the lateral grip for each curvature, at most ``ceiling``."""
        return np.array([min(ceiling, self.cornering_limit(k)) for k in curvature.tolist()])

    def cornering_limit(self, curvature: float) -> float:
        """Largest ``u`` for which the lateral grip is sufficient; infinite if never exceeded.

        ``m u |κ| <= μ (W + k u)`` gives ``u <= μ W / (m |κ| - μ k)``. When the denominator is not
        positive, downforce grows at least as fast as the demand and grip sets no limit.
        """
        margin = self.mass_kg * abs(curvature) - self.lateral_friction * self.downforce_factor
        capacity = self.lateral_friction * self.weight_n
        return capacity / margin if margin * 1e12 > capacity else math.inf

    def stiffness_bound(self) -> float:
        """Bound (1/m) on the growth of the acceleration limits with ``u``.

        Both limits increase with ``u`` only through downforce and resistances. The implicit steps
        of the solver have a single solution when ``2 * step * stiffness_bound() < 1``.
        """
        grip = self.longitudinal_friction * self.downforce_factor
        resistance = self.drag_factor + self.rolling_coefficient * self.downforce_factor
        return (grip + resistance) / self.mass_kg

    def _top_speed(self) -> float:
        """Speed (m/s) at which the acceleration vanishes on a straight, starting from rest."""

        def margin(speed: float) -> float:
            return -self.drive_excess(speed * speed, 0.0, 0.0)

        if margin(0.0) <= 0.0:
            raise SolverError(
                f"{self.vehicle.id} : la force motrice ne suffit pas à mettre le véhicule en "
                "mouvement"
            )
        limit = self.powertrain.maximum_speed_mps
        starts = [piece.start_mps for piece in self.powertrain.pieces]
        for low, high in zip(starts, [*starts[1:], limit], strict=True):
            if margin(low) <= 0.0:
                return low
            # The force may drop at ``high`` because of a gear change: stay just below it.
            end = math.nextafter(high, 0.0)
            if margin(end) <= 0.0:
                return float(brentq(margin, low, end, xtol=1e-12))
        return limit


def check_step(dynamics: VehicleDynamics, step_m: float) -> None:
    """Refuse a mesh too coarse for the implicit steps to have a single solution."""
    bound = dynamics.stiffness_bound()
    if 2.0 * step_m * bound >= 0.5:
        raise ConfigurationError(
            f"pas de {step_m} m trop grand pour {dynamics.vehicle.id} : "
            f"au plus {0.25 / bound:.1f} m"
        )
