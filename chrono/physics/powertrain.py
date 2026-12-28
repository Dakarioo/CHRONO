"""Power available at the driven wheels with the best gear engaged.

The power curve is linear between its points, and the engine speed is proportional to the vehicle
speed in a given gear. The wheel power is therefore piecewise linear in speed for each gear, and so
is its maximum over the gears. The envelope below stores the exact linear pieces: no tabulation
error is introduced.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from itertools import combinations, pairwise
from typing import NamedTuple

from chrono.core.errors import ConfigurationError
from chrono.vehicles.model import Vehicle


class PowerPiece(NamedTuple):
    """Wheel power ``intercept_w + slope_n * v`` from ``start_mps`` to the next piece."""

    start_mps: float
    intercept_w: float
    slope_n: float
    gear: int


class WheelPowerEnvelope:
    """Maximum wheel power as a function of the vehicle speed, with ideal gear changes.

    Below the lowest usable engine speed in first gear, the clutch is assumed to slip and the engine
    to deliver the torque it has at that speed: the driving force is constant down to standstill.
    """

    def __init__(self, vehicle: Vehicle) -> None:
        engine, transmission = vehicle.engine, vehicle.transmission
        self._rpm_per_mps = tuple(
            ratio * transmission.final_drive_ratio / vehicle.wheel_radius_m * 30.0 / math.pi
            for ratio in transmission.gear_ratios
        )
        self.minimum_rpm = engine.power_curve[0][0]
        self.maximum_rpm = engine.power_curve[-1][0]
        wheel_power = 1000.0 * engine.max_power_kw * transmission.efficiency
        curves = [
            [(rpm / factor, fraction * wheel_power) for rpm, fraction in engine.power_curve]
            for factor in self._rpm_per_mps
        ]
        curves[0].insert(0, (0.0, 0.0))
        self.pieces = tuple(_upper_envelope(curves))
        self._starts = [piece.start_mps for piece in self.pieces]
        #: Speed at the rev limiter in the highest gear.
        self.maximum_speed_mps = curves[-1][-1][0]

    def _piece(self, speed_mps: float) -> PowerPiece:
        return self.pieces[bisect_right(self._starts, speed_mps) - 1]

    def force(self, speed_mps: float) -> float:
        """Driving force at the wheels (N), before any grip limit. Zero beyond the rev limiter."""
        if speed_mps > self.maximum_speed_mps:
            return 0.0
        _, intercept, slope, _ = self.pieces[bisect_right(self._starts, speed_mps) - 1]
        return slope + intercept / speed_mps if intercept else slope

    def gear(self, speed_mps: float) -> int:
        """Gear (from 1) that gives the largest force at this speed."""
        return self._piece(speed_mps).gear

    def engine_rpm(self, speed_mps: float) -> float:
        """Engine speed in that gear, not lower than the slipping-clutch speed."""
        return max(self.minimum_rpm, speed_mps * self._rpm_per_mps[self.gear(speed_mps) - 1])


def _upper_envelope(curves: list[list[tuple[float, float]]]) -> list[PowerPiece]:
    """Exact maximum of several piecewise linear curves, one per gear."""
    knots = sorted({speed for curve in curves for speed, _ in curve})
    pieces: list[PowerPiece] = []
    for low, high in pairwise(knots):
        middle = 0.5 * (low + high)
        lines = []
        for gear, curve in enumerate(curves, start=1):
            for (v0, p0), (v1, p1) in pairwise(curve):
                if v0 <= middle < v1:
                    slope = (p1 - p0) / (v1 - v0)
                    # A curve that starts at the origin keeps an intercept of exactly zero.
                    lines.append((p0 - slope * v0 if v0 else p0, slope, gear))
        if not lines:
            raise ConfigurationError(
                f"transmission : aucun rapport utilisable entre {low:.1f} et {high:.1f} m/s"
            )
        cuts = {low, high}
        for (a0, b0, _), (a1, b1, _) in combinations(lines, 2):
            if b0 != b1 and low < (crossing := (a1 - a0) / (b0 - b1)) < high:
                cuts.add(crossing)
        for start, end in pairwise(sorted(cuts)):
            centre = 0.5 * (start + end)
            best = max(lines, key=lambda line: line[0] + line[1] * centre)
            pieces.append(PowerPiece(start, *best))
    return pieces
