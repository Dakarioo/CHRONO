"""Geometry of the trajectories, checked without any optimiser."""

import csv
import json
import math
from pathlib import Path

import numpy as np
import pytest

from chrono import SimulationSettings, Track, load_track, load_vehicle, simulate_lap
from chrono.core.errors import ConfigurationError, ExportError, TrackGeometryError
from chrono.tracks import SegmentCenterline, track_from_dict
from chrono.tracks.geometry import CurvaturePiece
from chrono.trajectories import (
    LateralOffset,
    OffsetCenterline,
    Trajectory,
    constant_offset,
    load_trajectory,
    offset_bounds,
    parameter_count,
    trajectory_from_dict,
    trajectory_to_dict,
)
from chrono.trajectories.model import _crossings

TRACKS = ("oval", "technical", "fast")


def circle(radius: float = 50.0, width: float = 12.0) -> Track:
    line = SegmentCenterline([CurvaturePiece(2 * math.pi * radius, 1 / radius, 1 / radius)])
    return Track("circle", "Cercle", line, width_m=width)


def random_trajectory(name: str, seed: int = 0, share: float = 0.6) -> Trajectory:
    track = load_track(name)
    count = parameter_count(track, 20.0)
    low, high = offset_bounds(track, 1.2, count)
    values = np.random.default_rng(seed).uniform(low, high) * share
    return Trajectory(track, values)


class TestOffset:
    @pytest.mark.parametrize("offset", [-4.0, 0.0, 3.0])
    def test_parallel_to_a_circle(self, offset: float) -> None:
        """A positive offset moves to the inside of a left-hand corner."""
        line = constant_offset(circle(), offset)
        radius = 50.0 - offset
        assert line.length_m == pytest.approx(2 * math.pi * radius, rel=1e-12)
        mesh = line.mesh(1.0)
        np.testing.assert_allclose(mesh.curvature_1pm, 1 / radius, rtol=1e-12)
        np.testing.assert_allclose(np.hypot(mesh.x_m, mesh.y_m - 50.0), radius, rtol=1e-12)
        assert line.report.valid

    def test_parallel_to_the_oval(self) -> None:
        """Any closed line that turns once is ``2 π n`` shorter at a distance ``n`` inside."""
        track = load_track("oval")
        line = constant_offset(track, 2.0)
        assert line.length_m == pytest.approx(track.length_m - 2 * math.pi * 2.0, rel=1e-12)
        report = line.report
        assert report.max_curvature_1pm == pytest.approx(1 / 108.0, rel=1e-9)
        assert report.min_edge_distance_m == pytest.approx(5.0)

    def test_straight(self) -> None:
        """On a straight, ``κ = n'' / (1 + n'²)^1.5``."""
        track = load_track("fast")
        line = random_trajectory("fast").line
        position = np.linspace(280.0, 400.0, 200)
        assert np.abs(track.centerline.evaluate(position).curvature).max() < 1e-12
        assert np.abs(line.base.bend(position)[0]).max() < 1e-6
        state = line.state(position)
        _, first, second = line.offset.evaluate(position)
        np.testing.assert_allclose(state.curvature, second / (1 + first**2) ** 1.5, atol=2e-6)

    @pytest.mark.parametrize("name", TRACKS)
    def test_curvature_and_length_match_the_coordinates(self, name: str) -> None:
        """Independent check: finite differences of x and y only."""
        line = random_trajectory(name)
        mesh = line.mesh(0.1)
        x, y = (np.concatenate([v[-1:], v, v[:1]]) for v in (mesh.x_m, mesh.y_m))
        dx, dy = (x[2:] - x[:-2]) / 0.2, (y[2:] - y[:-2]) / 0.2
        ddx, ddy = (np.diff(v, 2) / 0.01 for v in (x, y))
        curvature = (dx * ddy - dy * ddx) / np.hypot(dx, dy) ** 3
        assert np.abs(curvature - mesh.curvature_1pm).max() < 5e-3 * line.report.max_curvature_1pm
        assert np.hypot(np.diff(x[1:]), np.diff(y[1:])).sum() == pytest.approx(
            line.length_m, rel=1e-6
        )

    def test_works_on_a_line_defined_by_points(self) -> None:
        angle = 2 * np.pi * np.arange(40) / 40
        points = np.column_stack([90 * np.cos(angle), 60 * np.sin(angle)]).tolist()
        track = track_from_dict({"id": "loop", "name": "B", "points": points, "width_m": 10.0})
        values = 2.0 * np.cos(2 * np.pi * np.arange(16) / 16)
        line = Trajectory(track, values).check()
        mesh = line.mesh(0.25)
        turn = np.diff(mesh.heading_rad) / mesh.step_m
        middle = 0.5 * (mesh.curvature_1pm[1:] + mesh.curvature_1pm[:-1])
        assert np.abs(turn - middle).max() < 1e-4

    def test_basis_and_evaluation_agree(self) -> None:
        offset = LateralOffset(100.0, np.random.default_rng(0).normal(size=11))
        position = np.linspace(0, 100, 301)
        for derivative, values in enumerate(offset.evaluate(position)):
            basis = offset.basis(position, derivative)
            np.testing.assert_allclose(basis @ offset.coefficients, values, atol=1e-12)
            np.testing.assert_allclose(basis[0], basis[-1], atol=1e-12)


class TestCenteredTrajectory:
    @pytest.mark.parametrize("name", TRACKS)
    @pytest.mark.parametrize("model", ["1.0.0", "2.0.0"])
    def test_gives_back_the_lap_of_the_centerline(self, name: str, model: str) -> None:
        settings = SimulationSettings(step_m=1.0, physics_model=model)
        track, vehicle = load_track(name), load_vehicle("prototype")
        center = simulate_lap(vehicle, track, settings=settings)
        line = simulate_lap(vehicle, constant_offset(track), settings=settings)
        assert line.lap_time_s == pytest.approx(center.lap_time_s, rel=1e-12)
        for channel in ("x_m", "y_m", "speed_mps", "heading_rad", "track_distance_m"):
            np.testing.assert_allclose(
                line.telemetry[channel], center.telemetry[channel], atol=1e-6
            )


class TestSmoothAxis:
    @pytest.mark.parametrize("name", TRACKS)
    def test_stays_close_to_the_centerline(self, name: str) -> None:
        track = load_track(name)
        line = Trajectory(track, np.zeros(parameter_count(track, 20.0)))
        assert np.abs(line.mesh(0.5).lateral_offset_m).max() < 6e-3
        vehicle = load_vehicle("prototype")
        smooth, exact = (simulate_lap(vehicle, path).lap_time_s for path in (line, track))
        assert smooth == pytest.approx(exact, rel=1.5e-3)

    def test_removes_the_jumps_of_curvature(self) -> None:
        """Shifted from the exact axis, a line gets a step ``n n' Δκ'`` at each clothoid."""
        track = load_track("technical")
        values = 3.0 * np.sin(2 * np.pi * 7 * np.arange(100) / 100)
        around = track.centerline.breaks[1:-1, None] + np.array([-1e-3, 1e-3])
        jumps = {}
        for axis in ("exact", "smooth"):
            line = Trajectory(track, values, axis=axis).line  # type: ignore[arg-type]
            curvature = line.state(around.ravel()).curvature.reshape(-1, 2)
            jumps[axis] = np.abs(np.diff(curvature)).max()
        assert jumps["exact"] > 5e-4
        assert jumps["smooth"] < 1e-5

    def test_unknown_axis(self) -> None:
        with pytest.raises(ConfigurationError, match="axis"):
            Trajectory(load_track("oval"), np.zeros(20), axis="other")  # type: ignore[arg-type]


class TestMesh:
    @pytest.mark.parametrize("name", TRACKS)
    def test_closed_and_uniform(self, name: str) -> None:
        line = random_trajectory(name, 3)
        mesh = line.mesh(0.5)
        chords = np.hypot(
            np.diff(mesh.x_m, append=mesh.x_m[:1]), np.diff(mesh.y_m, append=mesh.y_m[:1])
        )
        assert chords.max() <= mesh.step_m * (1 + 1e-9)
        assert chords.min() > 0.999 * mesh.step_m
        assert line.line.closure_gap_m < 1e-9
        assert mesh.track_distance_m[0] == pytest.approx(0, abs=1e-6) or mesh.track_distance_m[
            0
        ] == pytest.approx(line.reference_length_m, abs=1e-6)
        assert (np.diff(mesh.track_distance_m[1:]) > 0).all()

    def test_telemetry_reports_the_position_on_the_track(self) -> None:
        line = random_trajectory("oval")
        lap = simulate_lap(load_vehicle("club_sport"), line)
        assert lap.distance_m == pytest.approx(line.length_m)
        assert lap.telemetry["track_distance_m"][-1] == pytest.approx(line.track.length_m)
        assert np.abs(lap.telemetry["lateral_offset_m"]).max() > 0.5
        assert lap.summary()["track"]["id"] == "oval"
        assert lap.summary()["trajectory"]["length_m"] == line.length_m


class TestLimits:
    def test_width_is_the_total_width(self) -> None:
        left, right = load_track("fast").widths(np.array([0.0, 100.0]))
        assert left.tolist() == right.tolist() == [6.0, 6.0]

    @pytest.mark.parametrize("name", TRACKS)
    @pytest.mark.parametrize("seed", range(3))
    def test_bounded_coefficients_never_leave_the_track(self, name: str, seed: int) -> None:
        line = random_trajectory(name, seed, share=1.0)
        half = 0.5 * float(line.track.width_m or 0)
        assert np.abs(line.mesh(0.25).lateral_offset_m).max() <= half - 1.2 + 1e-4
        assert line.report.min_edge_distance_m >= 1.2 - 1e-4

    def test_variable_widths(self) -> None:
        data = dict(load_track("oval").source)
        del data["width_m"]
        data["width_left_m"] = [[0.0, 5.0], [500.0, 8.0], [600.0, 3.0]]
        data["width_right_m"] = 7.0
        track = track_from_dict(data)
        left, right = track.widths(np.array([0.0, 250.0, 600.0, track.length_m]))
        assert left.tolist() == pytest.approx([5.0, 6.5, 3.0, 5.0])
        assert set(right.tolist()) == {7.0}
        count = parameter_count(track, 20.0)
        low, high = offset_bounds(track, 1.0, count)
        assert low.tolist() == pytest.approx([-6.0] * count, abs=1e-3)
        for values in (low, high):
            Trajectory(track, values, margin_m=1.0).check()

    def test_leaving_the_track_is_an_error(self) -> None:
        with pytest.raises(TrackGeometryError, match="d'un bord"):
            constant_offset(load_track("oval"), 6.5)
        assert constant_offset(load_track("oval"), 6.5, margin_m=0.4).report.valid

    def test_too_narrow_track(self) -> None:
        track = circle(width=2.0)
        with pytest.raises(TrackGeometryError, match="trop étroit"):
            offset_bounds(track, 1.2, 16)

    def test_unknown_width(self) -> None:
        track = Track("t", "T", load_track("oval").centerline)
        with pytest.raises(ConfigurationError, match="largeur inconnue"):
            offset_bounds(track, 1.2, 16)

    @pytest.mark.parametrize(
        "widths",
        [
            {"width_left_m": 5.0},
            {"width_m": 10.0, "width_left_m": 5.0, "width_right_m": 5.0},
            {"width_left_m": [[0, 5]], "width_right_m": 5.0},
            {"width_left_m": [[10, 5], [0, 5]], "width_right_m": 5.0},
            {"width_left_m": [[0, 5], [9999, 5]], "width_right_m": 5.0},
            {"width_left_m": [[0, 5], 3], "width_right_m": 5.0},
            {"width_left_m": -1.0, "width_right_m": 5.0},
        ],
    )
    def test_invalid_widths(self, widths: dict[str, object]) -> None:
        data = {k: v for k, v in load_track("oval").source.items() if k != "width_m"}
        with pytest.raises(ConfigurationError):
            track_from_dict(data | widths)


class TestSingularities:
    def test_offset_beyond_the_centre_of_a_corner(self) -> None:
        track = circle(radius=10.0, width=30.0)
        with pytest.raises(TrackGeometryError, match="centre de courbure"):
            constant_offset(track, 9.8, margin_m=1.0)

    def test_corner_without_transition_makes_a_kink(self) -> None:
        """The normal turns abruptly where the curvature jumps: only parallel lines stay smooth."""
        track = track_from_dict(
            {
                "id": "stadium",
                "name": "Stade",
                "width_m": 12.0,
                "segments": [
                    {"type": "straight", "length_m": 100.0},
                    {"type": "corner", "radius_m": 30.0, "angle_deg": 180.0},
                ]
                * 2,
            }
        )
        assert constant_offset(track, 3.0).report.valid
        values = np.where(np.arange(20) % 4 < 2, 4.0, -4.0)
        line = Trajectory(track, values, axis="exact")
        assert any("anguleux" in problem for problem in line.report.problems)
        assert Trajectory(track, values).report.max_kink_rad < 1e-3

    def test_loops_are_detected(self) -> None:
        line = random_trajectory("oval")
        assert line.report.extra_crossings == 0
        t = 0.01 + 2 * np.pi * np.arange(101) / 101
        assert _crossings(np.sin(t), np.sin(2 * t)) == 1
        assert _crossings(np.cos(t), np.sin(t)) == 0

    def test_invalid_offsets(self) -> None:
        with pytest.raises(TrackGeometryError):
            LateralOffset(100.0, np.zeros(3))
        with pytest.raises(TrackGeometryError):
            LateralOffset(100.0, np.array([0.0, np.nan, 0, 0, 0]))
        with pytest.raises(TrackGeometryError, match="couvre"):
            OffsetCenterline(load_track("oval").centerline, LateralOffset(100.0, np.zeros(8)))


class TestFiles:
    def test_round_trip(self, tmp_path: Path) -> None:
        line = random_trajectory("technical")
        definition, points = line.export(tmp_path)
        again = load_trajectory(tmp_path)
        assert load_trajectory(definition).source == line.source
        np.testing.assert_array_equal(again.coefficients, line.coefficients)
        vehicle = load_vehicle("club_sport")
        laps = [simulate_lap(vehicle, path) for path in (line, again)]
        assert laps[0].lap_time_s == laps[1].lap_time_s
        assert laps[0].simulation_id == laps[1].simulation_id
        with points.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        width = [
            math.dist(
                (float(r["left_x_m"]), float(r["left_y_m"])),
                (float(r["right_x_m"]), float(r["right_y_m"])),
            )
            for r in rows
        ]
        assert width == pytest.approx([10.0] * len(rows))
        assert rows[0]["x_m"] == rows[-1]["x_m"]

    def test_invalid_files(self, tmp_path: Path) -> None:
        data = trajectory_to_dict(random_trajectory("oval"))
        for change in (
            {"format": "other"},
            {"version": "2.0.0"},
            {"offset_m": 3},
            {"offset_m": [1.0, "a"]},
            {"colour": 1},
            {"offset_m": [50.0] * 30},
        ):
            with pytest.raises(ConfigurationError):
                trajectory_from_dict(data | change)
        path = tmp_path / "broken.json"
        path.write_text(json.dumps(data | {"offset_m": 3}), encoding="utf-8")
        with pytest.raises(ConfigurationError, match=r"broken\.json"):
            load_trajectory(path)

    def test_track_without_definition_or_unwritable_directory(self, tmp_path: Path) -> None:
        with pytest.raises(ExportError, match="sans définition"):
            constant_offset(circle()).export(tmp_path)
        obstacle = tmp_path / "file"
        obstacle.write_text("", encoding="utf-8")
        with pytest.raises(ExportError):
            random_trajectory("oval").export(obstacle)
