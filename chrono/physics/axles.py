"""Model 2.0: two axles, longitudinal load transfer and load-sensitive tyres.

Loads. With ``a`` the longitudinal acceleration and ``u = v²``::

    N_front = φ W + φa k u - m a h / L        N_rear = (1-φ) W + (1-φa) k u + m a h / L

Their sum is the weight plus the downforce, whatever ``a``. The aerodynamic balance ``φa`` includes
the moment of the drag.

Tyres. The peak lateral force of an axle carrying ``N`` on two wheels is ``C(N) = μ(N) N`` with
``μ(N) = μ_ref (N / 2 N_ref)^-k``. The coefficient stays positive and the force always grows with
the load. Below a quarter of the reference load, for lack of any justification to extrapolate, the
coefficient keeps the value it has there.

Each axle carries its static share of the lateral force, as the balance of yaw moments requires in
steady cornering, and stays inside its own friction ellipse::

    hypot(Fx_i / ρ, Fy_i) <= C(N_i)        ρ = longitudinal / lateral grip

Load and acceleration depend on each other. ``C`` is concave and the loads are affine in ``(u, a)``,
so ``hypot(...) - C(N)`` is convex in ``(u, a)``: along any straight line the admissible states form
one interval. The solver, whose implicit step is such a line, therefore finds its limit with a
single scalar search instead of nested iterations.

With ``k = 0``, ``h = 0``, ``φa = φ``, a brake balance of ``φ`` and the driven axle carrying the
``driven_load_fraction`` of the model 1.0, the equations reduce exactly to those of that model.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

from chrono.core.errors import ConfigurationError, SolverError
from chrono.core.roots import last_feasible
from chrono.physics.dynamics import VehicleDynamics
from chrono.physics.environment import Environment
from chrono.vehicles.model import Vehicle

#: Ratio to the reference load below which the friction coefficient stops increasing.
MINIMUM_LOAD_RATIO = 0.25
_TOLERANCE = 1e-10


class AxleDynamics(VehicleDynamics):
    """Physical limits of one vehicle described axle by axle."""

    model_version = "2.0.0"

    def __init__(self, vehicle: Vehicle, environment: Environment | None = None) -> None:
        chassis = vehicle.chassis
        if chassis is None:
            raise ConfigurationError(
                f"{vehicle.id} : le modèle physique 2.x demande une section « chassis »"
            )
        self.front_share = chassis.front_weight_fraction
        self.front_downforce = chassis.front_downforce_fraction
        self.front_drive = chassis.front_drive_fraction
        self.front_brake = chassis.front_brake_fraction
        #: Load (N) moved from the front to the rear axle for each m/s² of acceleration.
        self.transfer = vehicle.mass_kg * chassis.center_of_gravity_height_m / chassis.wheelbase_m
        self.sensitivity = chassis.tire_load_sensitivity
        self.axle_reference_load_n = 2.0 * chassis.tire_reference_load_n
        self._threshold = MINIMUM_LOAD_RATIO * self.axle_reference_load_n
        self._largest_ratio = math.pow(MINIMUM_LOAD_RATIO, -self.sensitivity)
        self._grip_ratio = vehicle.tires.longitudinal_friction_ratio
        super().__init__(vehicle, environment)

    # Axles ------------------------------------------------------------------------------------

    def axle_loads(self, u: float, acceleration: float) -> tuple[float, float]:
        """Vertical loads (N) of the front and rear axles. A negative load means a lifted axle."""
        downforce = self.downforce_factor * u
        shift = self.transfer * acceleration
        return (
            self.front_share * self.weight_n + self.front_downforce * downforce - shift,
            (1.0 - self.front_share) * self.weight_n
            + (1.0 - self.front_downforce) * downforce
            + shift,
        )

    def axle_capacity(self, load: float) -> float:
        """Peak lateral force (N) of an axle. Negative for a lifted axle, hence never admissible."""
        if load < self._threshold:
            return self.lateral_friction * self._largest_ratio * load
        ratio = math.pow(load / self.axle_reference_load_n, -self.sensitivity)
        return self.lateral_friction * ratio * load

    def axle_usages(self, u: float, curvature: float, acceleration: float) -> tuple[float, float]:
        """Position of each axle inside its friction ellipse, 1 being the limit."""
        force = self.longitudinal_force(u, acceleration)
        front = self.front_drive if force > 0 else self.front_brake
        lateral = self.mass_kg * u * curvature
        load_front, load_rear = self.axle_loads(u, acceleration)
        usages = []
        for load, longitudinal, side in (
            (load_front, front * force, self.front_share * lateral),
            (load_rear, (1.0 - front) * force, (1.0 - self.front_share) * lateral),
        ):
            demand = math.hypot(longitudinal / self._grip_ratio, side)
            capacity = self.axle_capacity(load)
            usages.append(demand / capacity if capacity > 0 else math.inf if demand else 0.0)
        return usages[0], usages[1]

    def _axle_excess(
        self, u: float, curvature: float, acceleration: float, force: float, front: float
    ) -> float:
        """Force (N) in excess of the ellipse on the worst axle; ``force`` is split by ``front``."""
        lateral = self.mass_kg * u * curvature
        load_front, load_rear = self.axle_loads(u, acceleration)
        demand = force / self._grip_ratio
        return max(
            math.hypot(front * demand, self.front_share * lateral) - self.axle_capacity(load_front),
            math.hypot((1.0 - front) * demand, (1.0 - self.front_share) * lateral)
            - self.axle_capacity(load_rear),
        )

    def _coasting_excess(self, u: float, curvature: float) -> float:
        acceleration = -self.resistance(u) / self.mass_kg
        return self._axle_excess(u, curvature, acceleration, 0.0, 0.0)

    # Interface of the solver --------------------------------------------------------------------

    def drive_excess(self, u: float, curvature: float, acceleration: float) -> float:
        """Coasting is always admissible here: ``speed_caps`` deals with the lateral limit."""
        force = self.mass_kg * acceleration + self.resistance(u)
        if force <= 0.0:
            return (min(0.0, self._coasting_excess(u, curvature)) + force) / self.mass_kg
        return (
            max(
                force - self.powertrain.force(math.sqrt(u)),
                self._axle_excess(u, curvature, acceleration, force, self.front_drive),
            )
            / self.mass_kg
        )

    def brake_excess(self, u: float, curvature: float, acceleration: float) -> float:
        force = self.mass_kg * acceleration + self.resistance(u)
        if force >= 0.0:
            return (min(0.0, self._coasting_excess(u, curvature)) - force) / self.mass_kg
        return (
            max(
                -force - self.brake_force_n,
                self._axle_excess(u, curvature, acceleration, force, self.front_brake),
            )
            / self.mass_kg
        )

    def max_acceleration(self, u: float, curvature: float) -> float:
        coasting = -self.resistance(u) / self.mass_kg
        return self._search(
            lambda extra: self.drive_excess(u, curvature, coasting + extra),
            coasting,
            self.powertrain.force(math.sqrt(u)) / self.mass_kg,
        )

    def max_deceleration(self, u: float, curvature: float) -> float:
        coasting = self.resistance(u) / self.mass_kg
        return self._search(
            lambda extra: self.brake_excess(u, curvature, -coasting - extra),
            coasting,
            self.brake_force_n / self.mass_kg,
        )

    @staticmethod
    def _search(excess: Callable[[float], float], coasting: float, largest: float) -> float:
        """Coasting value plus the largest admissible contribution of the tyres."""
        above = excess(largest)
        if above <= _TOLERANCE:
            return coasting + largest
        below = excess(0.0)
        if below > 0.0:  # Beyond the lateral limit, only coasting is left.
            return coasting
        return coasting + last_feasible(excess, 0.0, below, largest, above, _TOLERANCE)

    def lateral_usage(self, u: float, curvature: float) -> float:
        """Lateral usage of the worst axle while coasting. Above 1, the car cannot follow."""
        return max(self.axle_usages(u, curvature, -self.resistance(u) / self.mass_kg))

    def grip_usage(self, u: float, curvature: float, acceleration: float) -> float:
        return max(self.axle_usages(u, curvature, acceleration))

    # Lateral limit ------------------------------------------------------------------------------

    def _coasting_axles(self) -> tuple[tuple[float, float, float], ...]:
        """For each axle while coasting: its share of the lateral force and its load ``A + B u``."""
        front_0, rear_0 = self.axle_loads(0.0, -self.resistance(0.0) / self.mass_kg)
        front_1, rear_1 = self.axle_loads(1.0, -self.resistance(1.0) / self.mass_kg)
        return (
            (self.front_share, front_0, front_1 - front_0),
            (1.0 - self.front_share, rear_0, rear_1 - rear_0),
        )

    def speed_caps(self, curvature: NDArray[np.float64], ceiling: float) -> NDArray[np.float64]:
        """Largest ``u`` at which a coasting car holds each curvature, at most ``ceiling``.

        For each axle, demand minus capacity is convex in ``u`` and negative at rest. It has a
        single root, which Newton's iterations reach from above without ever crossing it.

        Coasting is a reference state, not the best one: braking slightly loads the front axle and
        can raise the limit a little. Ignoring it keeps this limit independent of the acceleration.
        """
        demand = self.mass_kg * np.abs(curvature)
        u = np.full(len(curvature), float(ceiling))
        for share, constant, slope in self._coasting_axles():
            for _ in range(100):
                load = constant + slope * u
                low = load < self._threshold
                ratio = np.maximum(load, self._threshold) / self.axle_reference_load_n
                friction = self.lateral_friction * ratio**-self.sensitivity
                excess = share * demand * u - friction * load
                growth = np.where(low, friction, (1.0 - self.sensitivity) * friction) * slope
                step = np.where(excess > 0, excess / np.maximum(share * demand - growth, 1e-300), 0)
                u = u - step
                if (step <= 1e-14 * u).all():
                    break
            else:
                raise SolverError("la vitesse limite en virage n'a pas convergé")
        return u

    def cornering_limit(self, curvature: float) -> float:
        """Same as ``speed_caps`` for one curvature; infinite above twice the rev-limited speed."""
        ceiling = 4.0 * self.powertrain.maximum_speed_mps**2
        limit = float(self.speed_caps(np.array([curvature]), ceiling)[0])
        return limit if limit < ceiling else math.inf

    def stiffness_bound(self) -> float:
        return self._largest_ratio * super().stiffness_bound()
