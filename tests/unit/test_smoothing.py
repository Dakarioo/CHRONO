"""Regularisation of noisy reference points."""

import numpy as np
import pytest

from chrono import SimulationSettings, load_track, load_vehicle, simulate_lap
from chrono.core.errors import ConfigurationError, TrackGeometryError
from chrono.tracks import SplineCenterline, Track, track_from_dict
from chrono.tracks.smoothing import smooth_points

NOISE = 0.05


def noisy(points: np.ndarray, seed: int, noise: float = NOISE) -> np.ndarray:
    return points + np.random.default_rng(seed).normal(0.0, noise, points.shape)


def circle(radius: float = 100.0, count: int = 60) -> np.ndarray:
    angle = 2 * np.pi * np.arange(count) / count
    return radius * np.column_stack([np.cos(angle), np.sin(angle)])


def fast_points(spacing: float = 15.0) -> np.ndarray:
    line = load_track("fast").centerline
    count = round(line.length_m / spacing)
    nodes = line.evaluate(line.length_m / count * np.arange(count))
    return np.column_stack([nodes.x, nodes.y])


def worst_curvature_error(points: np.ndarray, expected: float) -> float:
    line = SplineCenterline(points)
    curvature = line.evaluate(np.linspace(0, line.length_m, 500, endpoint=False)).curvature
    return float(np.abs(curvature - expected).max())


@pytest.mark.parametrize("noise", [NOISE, None])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_noise_on_a_circle_is_removed(seed: int, noise: float | None) -> None:
    points = noisy(circle(), seed)
    raw, smooth = (worst_curvature_error(p, 0.01) for p in (points, smooth_points(points, noise)))
    assert smooth < 0.35 * raw


def test_exact_points_are_kept() -> None:
    smooth = smooth_points(fast_points(), 1e-6)
    assert len(smooth) == 3 * len(fast_points())
    np.testing.assert_allclose(smooth[0], fast_points()[0], atol=1e-3)


def test_smoothed_line_stays_close_to_the_true_one() -> None:
    line = load_track("fast").centerline
    count = 3 * len(fast_points())
    truth = line.evaluate(line.length_m / count * np.arange(count))
    smooth = smooth_points(noisy(fast_points(), 7), NOISE)
    normal = np.column_stack([-np.sin(truth.heading), np.cos(truth.heading)])
    offset = ((smooth - np.column_stack([truth.x, truth.y])) * normal).sum(axis=1)
    assert np.sqrt(np.mean(offset**2)) < NOISE


@pytest.mark.parametrize(("vehicle", "bound"), [("club_sport", 0.3), ("prototype", 1.0)])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_noise_barely_changes_the_lap(vehicle: str, bound: float, seed: int) -> None:
    """Interpolated without smoothing, the same points cost 3 to 7 % of the lap time."""
    car, settings = load_vehicle(vehicle), SimulationSettings(step_m=1.0)
    data = {"id": "noisy", "name": "Bruité", "points": noisy(fast_points(), seed).tolist()}
    reference = simulate_lap(car, load_track("fast"), settings=settings).lap_time_s
    raw, smooth = (
        100 * (simulate_lap(car, track_from_dict(track), settings=settings).lap_time_s / reference)
        - 100
        for track in (data, data | {"points_noise_m": NOISE})
    )
    assert raw > 2.5
    assert abs(smooth) < bound


def test_declared_noise_identifies_the_track() -> None:
    data = {"id": "loop", "name": "Boucle", "points": circle().tolist()}
    tracks = [track_from_dict(data | extra) for extra in ({}, {"points_noise_m": "auto"})]
    assert tracks[0].source != tracks[1].source
    plain = Track("loop", "Boucle", SplineCenterline(circle()))
    assert tracks[0].length_m == plain.length_m


@pytest.mark.parametrize("noise", [-0.1, 10.0, "low", True, None])
def test_invalid_noise_is_refused(noise: object) -> None:
    data = {"id": "loop", "name": "Boucle", "points": circle().tolist(), "points_noise_m": noise}
    with pytest.raises(ConfigurationError, match="points_noise_m"):
        track_from_dict(data)


def test_smoothing_needs_enough_points_and_real_points() -> None:
    data = {"id": "loop", "name": "Boucle", "points_noise_m": 0.05}
    with pytest.raises(ConfigurationError, match="au moins 20"):
        track_from_dict(data | {"points": circle(count=12).tolist()})
    with pytest.raises(TrackGeometryError, match="longueur nulle"):
        track_from_dict(data | {"points": [*circle().tolist(), circle()[0].tolist()]})
    with pytest.raises(ConfigurationError, match="réservé"):
        track_from_dict(data | {"segments": [{"type": "straight", "length_m": 10.0}]})
