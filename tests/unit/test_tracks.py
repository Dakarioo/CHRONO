import math
from typing import Any

import numpy as np
import pytest

from chrono import list_tracks, load_track
from chrono.core.errors import ConfigurationError, TrackGeometryError
from chrono.tracks import SplineCenterline, Track, track_from_dict

BUNDLED = ("fast", "oval", "technical")


def track(**values: Any) -> Track:
    return track_from_dict({"id": "test", "name": "Test"} | values)


def straight(length: float | str) -> dict[str, Any]:
    return {"type": "straight", "length_m": length}


def corner(radius: float, angle: float, transition: float = 0.0) -> dict[str, Any]:
    return {"type": "corner", "radius_m": radius, "angle_deg": angle, "transition_m": transition}


def circle(radius: float, count: int) -> np.ndarray:
    angle = 2 * np.pi * np.arange(count) / count
    return radius * np.column_stack([np.cos(angle), np.sin(angle)])


def test_bundled_tracks() -> None:
    assert list_tracks() == list(BUNDLED)


@pytest.mark.parametrize("name", BUNDLED)
class TestBundledTracks:
    def test_loop_is_closed_with_a_continuous_direction(self, name: str) -> None:
        line = load_track(name).centerline
        assert line.closure_gap_m < 1e-6
        ends = line.evaluate(np.array([0.0, line.length_m]))
        assert abs(ends.heading[1] - ends.heading[0]) == pytest.approx(2 * math.pi)
        assert ends.curvature[0] == pytest.approx(ends.curvature[1], abs=1e-12)

    def test_nodes_are_evenly_spaced(self, name: str) -> None:
        loaded = load_track(name)
        mesh = loaded.mesh(0.5)
        chord = np.hypot(
            np.diff(mesh.x_m, append=mesh.x_m[:1]), np.diff(mesh.y_m, append=mesh.y_m[:1])
        )
        assert mesh.step_m * len(mesh.x_m) == pytest.approx(loaded.length_m, rel=1e-12)
        # A chord is slightly shorter than its arc: by (κ h)² / 24 at most.
        bound = (np.abs(mesh.curvature_1pm).max() * mesh.step_m) ** 2 / 24
        assert chord.max() <= mesh.step_m * (1 + 1e-9)
        assert chord.min() >= mesh.step_m * (1 - 1.1 * bound - 1e-9)

    def test_curvature_is_the_derivative_of_the_positions(self, name: str) -> None:
        mesh = load_track(name).mesh(0.5)
        dx = np.roll(mesh.x_m, -1) - mesh.x_m
        dy = np.roll(mesh.y_m, -1) - mesh.y_m
        turn = np.angle(
            np.exp(1j * (np.arctan2(dy, dx) - np.arctan2(np.roll(dy, 1), np.roll(dx, 1))))
        )
        np.testing.assert_allclose(turn / mesh.step_m, mesh.curvature_1pm, atol=6e-4)

    def test_curvature_has_no_jump(self, name: str) -> None:
        curvature = load_track(name).mesh(0.5).curvature_1pm
        jump = np.abs(np.diff(curvature, append=curvature[:1])).max()
        assert jump < 0.06 * np.abs(curvature).max()

    def test_sections_cover_the_lap(self, name: str) -> None:
        loaded = load_track(name)
        sections = loaded.sections()
        assert sum(section.length_m for section in sections) == pytest.approx(loaded.length_m)
        assert {"straight", "left"} <= {section.kind for section in sections}

    def test_track_does_not_cross_itself(self, name: str) -> None:
        mesh = load_track(name).mesh(4.0)
        points = np.column_stack([mesh.x_m, mesh.y_m])
        distance = np.linalg.norm(points[:, None] - points[None], axis=2)
        index = np.arange(len(points))
        apart = np.abs(index[:, None] - index[None])
        far_along_the_lap = np.minimum(apart, len(points) - apart) * mesh.step_m > 60
        assert distance[far_along_the_lap].min() > 15


def test_oval_length_and_radius_are_exact() -> None:
    oval = load_track("oval")
    assert oval.length_m == pytest.approx(900 + 2 * (math.pi * 110 + 40), rel=1e-14)
    corners = [section for section in oval.sections() if section.kind != "straight"]
    assert [corner.minimum_radius_m for corner in corners] == pytest.approx([110, 110])


def test_stadium_without_transition() -> None:
    line = track(
        segments=[straight(100), corner(50, 180), straight(100), corner(50, 180)]
    ).centerline
    assert line.length_m == pytest.approx(200 + 100 * math.pi)
    opposite = line.evaluate(np.array([100 + 50 * math.pi]))
    assert (opposite.x[0], opposite.y[0]) == pytest.approx((100, 100))


def test_direction_of_travel_sets_the_sign_of_the_curvature() -> None:
    for angle in (90, -90):
        square = track(segments=[straight(80), corner(20, angle)] * 4)
        assert square.mesh(1.0).curvature_1pm.sum() * angle > 0


def test_auto_lengths_close_the_loop() -> None:
    # Rectangle whose first two sides are known: the others must be found.
    sides = [straight(100), corner(10, 90), straight(60), corner(10, 90)]
    line = track(
        segments=[*sides, straight("auto"), corner(10, 90), straight("auto"), corner(10, 90)]
    ).centerline
    assert line.length_m == pytest.approx(2 * (100 + 60) + 20 * math.pi)


@pytest.mark.parametrize(
    ("segments", "message"),
    [
        ([straight(100), corner(50, 180), straight(101), corner(50, 180)], "écart"),
        ([straight(100), corner(50, 170), straight(100), corner(50, 180)], "360"),
        ([straight("auto"), corner(50, 180), straight("auto"), corner(50, 180)], "parallèles"),
        ([straight("auto"), corner(50, 360)], "deux longueurs"),
        ([corner(50, 360, transition=400)], "trop court"),
        ([corner(2, 360)], "anguleux"),
        (
            [
                straight(10),
                corner(10, 90),
                straight("auto"),
                corner(10, 90),
                straight(5),
                corner(10, 90),
                straight("auto"),
                corner(10, 90),
            ],
            "parallèles",
        ),
        (
            [corner(50, 90), straight("auto"), corner(50, 90), straight("auto"), corner(5, 180)],
            "fermeture impossible",
        ),
    ],
)
def test_impossible_layouts_are_refused(segments: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(TrackGeometryError, match=message):
        track(segments=segments)


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"segments": [], "points": []},
        {"segments": []},
        {"segments": [{"type": "jump"}]},
        {"segments": [straight(-1)]},
        {"segments": [straight(1) | {"width": 3}]},
        {"points": "0,0"},
        {"points": [[0, 0], [1]]},
        {"points": [[0, 0], [1, "a"]]},
        {"segments": [corner(50, 360)], "start_line_m": 1e4},
        {"segments": [corner(50, 360)], "width_m": 0},
        {"segments": [corner(50, 360)], "surface": "wet"},
    ],
)
def test_invalid_definitions_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ConfigurationError):
        track(**values)


class TestSpline:
    def test_circle(self) -> None:
        line = SplineCenterline(circle(100, 60))
        assert line.length_m == pytest.approx(200 * math.pi, rel=1e-5)
        points = line.evaluate(np.linspace(0, line.length_m, 500))
        np.testing.assert_allclose(np.hypot(points.x, points.y), 100, atol=1e-3)
        np.testing.assert_allclose(points.curvature, 0.01, rtol=2e-3)

    def test_distance_is_the_arc_length(self) -> None:
        # Uneven spacing on an ellipse: the parameter of the spline is not the distance.
        angle = np.sort(np.random.default_rng(1).uniform(0, 2 * np.pi, 80))
        line = SplineCenterline(np.column_stack([300 * np.cos(angle), 120 * np.sin(angle)]))
        points = line.evaluate(np.linspace(0, line.length_m, 20001))
        travelled = np.hypot(np.diff(points.x), np.diff(points.y))
        np.testing.assert_allclose(travelled, line.length_m / 20000, rtol=1e-5)

    def test_repeated_first_point_is_explained(self) -> None:
        points = circle(100, 20)
        with pytest.raises(TrackGeometryError, match="ne pas répéter"):
            SplineCenterline(np.vstack([points, points[:1]]))

    @pytest.mark.parametrize(
        "points",
        [circle(100, 3), np.full((10, 2), np.nan), np.zeros((10, 3)), circle(2, 20)],
        ids=["too-few", "nan", "three-columns", "kink"],
    )
    def test_unusable_points_are_refused(self, points: np.ndarray) -> None:
        with pytest.raises(TrackGeometryError):
            SplineCenterline(points)

    def test_smooth_layout_is_recovered_from_its_points(self) -> None:
        """The two descriptions of a track agree when the points are dense and exact."""
        exact = load_track("oval").centerline
        count = 335
        nodes = exact.evaluate(exact.length_m / count * np.arange(count))
        spline = SplineCenterline(np.column_stack([nodes.x, nodes.y]))
        assert spline.length_m == pytest.approx(exact.length_m, abs=1e-3)
        distance = np.linspace(0, exact.length_m, 5000)[:-1]
        difference = spline.evaluate(distance).curvature - exact.evaluate(distance).curvature
        # The spline rings where the clothoids start: a few percent there, much less on average.
        assert np.abs(difference).max() < 0.03 / 110
        assert np.sqrt(np.mean(difference**2)) < 0.003 / 110


def test_mesh_step_is_validated() -> None:
    oval = load_track("oval")
    for step in (0, -1, math.nan, 500.0):
        with pytest.raises(ConfigurationError):
            oval.mesh(step)
