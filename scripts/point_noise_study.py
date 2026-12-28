"""Effect of the quality of reference points on the lap time.

The exact centerline of the ``fast`` track is sampled every 15 m, disturbed, then rebuilt by the
spline. The laps are compared with the one on the exact centerline.

Usage: ``uv run python scripts/point_noise_study.py``
"""

from __future__ import annotations

import statistics

import numpy as np

from chrono import SimulationSettings, load_track, load_vehicle, simulate_lap
from chrono.telemetry import LapResult
from chrono.tracks import SplineCenterline, Track

SPACING_M = 15.0
SETTINGS = SimulationSettings(step_m=1.0)
SEEDS = range(5)


def braking_zones(result: LapResult) -> int:
    braking = result.telemetry["longitudinal_acceleration_mps2"][:-1] < -1.0
    return int((braking & ~np.roll(braking, 1)).sum())


def main() -> None:
    exact = load_track("fast")
    line = exact.centerline
    count = round(line.length_m / SPACING_M)
    nodes = line.evaluate(line.length_m / count * np.arange(count))
    points = np.column_stack([nodes.x, nodes.y])
    print(f"{count} points, un tous les {SPACING_M:g} m ; médiane de {len(SEEDS)} tirages")
    for name in ("club_sport", "touring_race", "prototype"):
        vehicle = load_vehicle(name)
        reference = simulate_lap(vehicle, exact, settings=SETTINGS)
        print(f"{name} : {reference.lap_time_s:.3f} s, {braking_zones(reference)} freinages")
        for noise in (0.0, 0.005, 0.02, 0.05):
            gaps, zones = [], []
            for seed in SEEDS:
                shift = np.random.default_rng(seed).normal(0.0, noise, points.shape)
                track = Track("noisy", "Bruité", SplineCenterline(points + shift))
                result = simulate_lap(vehicle, track, settings=SETTINGS)
                gaps.append(100 * (result.lap_time_s / reference.lap_time_s - 1))
                zones.append(braking_zones(result))
            print(
                f"  bruit {100 * noise:4.1f} cm : {statistics.median(gaps):+.2f} % au tour, "
                f"{statistics.median(zones)} freinages"
            )


if __name__ == "__main__":
    main()
