"""Static figures of the trajectories, the setups and the drivers. Requires the ``plots`` extra."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from matplotlib.figure import Figure

from chrono.drivers import SessionResult
from chrono.optimization import OptimizationResult, SetupResult
from chrono.telemetry import LapResult, compare_laps
from chrono.trajectories import Trajectory, trajectory_points
from chrono.trajectories.files import COLUMNS
from chrono.validation.plots import (
    _COLORS,
    _INK,
    _KMH,
    _MUTED,
    _figure,
    _legend,
    _style,
    vehicle_colors,
)

_ROAD = "#ececec"
_LINE_NAMES = {"minimum_curvature": "courbure minimale", "minimum_time": "temps minimal"}
_START_NAMES = {
    "from_curvature": "départ : courbure minimale",
    "from_centerline": "départ : axe",
    "from_disturbed": "départ : ligne perturbée",
}
_SETUP_NAMES = {
    "downforce_coefficient": "Appui Cz",
    "final_drive_ratio": "Rapport final",
    "front_brake_fraction": "Freinage à l'avant",
}


def plot_trajectories(trajectories: Sequence[Trajectory], *, half_view_m: float = 70.0) -> Figure:
    """Lines on their track: the whole lap, then the tightest corner of the track."""
    track = trajectories[0].track
    figure = _figure(11, 5.2, f"Trajectoires sur le circuit {track.name} et limites de la piste")
    whole, detail = figure.subplots(1, 2)
    names = [column.name for column in COLUMNS]
    points = [
        dict(zip(names, trajectory_points(trajectory).T, strict=True))
        for trajectory in trajectories
    ]
    colors = dict(zip(("minimum_curvature", "minimum_time"), _COLORS, strict=False))
    first = points[0]
    for axes, width in ((whole, 1.4), (detail, 2.0)):
        for x, y in (("left_x_m", "left_y_m"), ("right_x_m", "right_y_m")):
            axes.plot(first[x], first[y], color=_MUTED, linewidth=0.8)
        axes.fill(
            np.concatenate([first["left_x_m"], first["right_x_m"][::-1]]),
            np.concatenate([first["left_y_m"], first["right_y_m"][::-1]]),
            color=_ROAD,
            linewidth=0,
        )
        axes.plot(
            first["center_x_m"],
            first["center_y_m"],
            color=_INK,
            linewidth=1.0,
            linestyle=(0, (5, 4)),
            label="axe du circuit",
        )
        for trajectory, data in zip(trajectories, points, strict=True):
            method = trajectory.method
            axes.plot(
                data["x_m"],
                data["y_m"],
                color=colors[method],
                linewidth=width,
                label=_LINE_NAMES[method],
            )
        axes.set_aspect("equal", adjustable="datalim" if axes is whole else "box")
    mesh = track.mesh(1.0)
    tightest = int(np.abs(mesh.curvature_1pm).argmax())
    middle_x, middle_y = float(mesh.x_m[tightest]), float(mesh.y_m[tightest])
    detail.set_xlim(middle_x - half_view_m, middle_x + half_view_m)
    detail.set_ylim(middle_y - half_view_m, middle_y + half_view_m)
    _style(whole, "Tour complet (m)")
    _style(detail, f"Virage le plus serré, à {mesh.distance_m[tightest]:.0f} m du départ")
    _legend(figure, whole)
    return figure


def plot_line_effect(centerline: LapResult, optimised: LapResult) -> Figure:
    """Curvature, speed and time gained, at the same positions along the track."""
    comparison = compare_laps(centerline, optimised)
    title = (
        f"{optimised.vehicle.name}, circuit {comparison.reference.label.split(', ')[-1]} : effet "
        f"de la trajectoire de temps minimal ({comparison.lap_time_difference_s:+.2f} s)"
    )
    figure = _figure(9.5, 7, title)
    curvature, speed, gain = figure.subplots(3, 1, sharex=True, height_ratios=[2, 3, 2])
    for lap, color, label in (
        (centerline, _MUTED, "axe du circuit"),
        (optimised, _COLORS[1], "temps minimal"),
    ):
        position = lap.telemetry["track_distance_m"][1:-1]
        style = {"color": color, "label": label, "linewidth": 1.6}
        curvature.plot(position, lap.telemetry["curvature_1pm"][1:-1], **style)
        speed.plot(position, lap.telemetry["speed_mps"][1:-1] * _KMH, **style)
    gain.plot(comparison.position_m, -comparison.delta_s, color=_COLORS[1], linewidth=1.6)
    _style(curvature, "Courbure de la ligne suivie", y="1/m")
    _style(speed, "Vitesse", y="km/h")
    speed.set_ylim(bottom=0)
    _style(gain, "Temps gagné depuis le départ", x="Abscisse le long de l'axe (m)", y="s")
    _legend(figure, speed)
    return figure


def plot_search(results: Sequence[OptimizationResult]) -> Figure:
    """Best lap time after each evaluation, one panel per track."""
    figure = _figure(11, 3.8, f"Convergence de la recherche, {results[0].lap.vehicle.name}")
    panels = figure.subplots(1, len(results), squeeze=False)[0]
    for axes, result in zip(panels, results, strict=True):
        used = 0
        for name, color in zip(_START_NAMES, _COLORS, strict=True):
            history = result.searches[name].history
            axes.plot(
                range(1, len(history) + 1),
                history,
                color=color,
                linewidth=1.8,
                label=_START_NAMES[name],
            )
            used = max(used, len(history))
        history = result.searches["final"].history
        axes.plot(
            range(used, used + len(history)),
            history,
            color=_INK,
            linewidth=1.8,
            label="suite de la meilleure",
        )
        best = min(history)
        # The first evaluations are far slower: the panel shows what happens near the best time.
        axes.set_ylim(best - 0.1, best + 0.06 * best)
        _style(axes, result.problem.track.name, x="Évaluations", y="s" if axes is panels[0] else "")
    _legend(figure, panels[0])
    return figure


def plot_drivers(sessions: Sequence[Sequence[SessionResult]]) -> Figure:
    """Lap times of each driver, one panel per track. Every valid lap is a dot."""
    first = sessions[0][0]
    figure = _figure(
        11, 3.6, f"Temps au tour des pilotes virtuels, {first.reference.vehicle.name} (simulation)"
    )
    panels = figure.subplots(1, len(sessions), squeeze=False, sharey=True)[0]
    generator = np.random.default_rng(0)
    for axes, group in zip(panels, sessions, strict=True):
        engine = group[0].reference.lap_time_s
        axes.axvline(engine, color=_INK, linewidth=1.4, linestyle=(0, (4, 3)), label="moteur")
        for row, (session, color) in enumerate(zip(group, _COLORS, strict=False)):
            times = session.lap_times_s
            height = row + generator.uniform(-0.28, 0.28, len(times))
            axes.plot(times, height, "o", color=color, markersize=3.5, alpha=0.55, mew=0)
            axes.plot(
                [times.mean()] * 2,
                [row - 0.38, row + 0.38],
                color=_INK,
                linewidth=2,
                label="moyenne" if row == 0 else None,
            )
        axes.set_yticks(range(len(group)), [session.driver.name for session in group])
        axes.invert_yaxis()
        path: Any = group[0].reference.track
        _style(axes, getattr(path, "track", path).name, x="s")
        axes.grid(visible=False, axis="y")
    _legend(figure, panels[0])
    return figure


def plot_setups(results: Sequence[SetupResult], names: Mapping[str, str]) -> Figure:
    """Time lost around the best setup of each vehicle, and gain over the initial setup."""
    track = results[0].lap.track
    figure = _figure(12, 3.8, f"Réglages sur le circuit {track.name}")
    panels = figure.subplots(1, 4, width_ratios=[3, 3, 3, 2.4])
    colors = vehicle_colors([result.vehicle.id for result in results])
    for axes, (parameter, title) in zip(panels, _SETUP_NAMES.items(), strict=False):
        for result in results:
            points = [p for p in result.sensitivity if p.parameter == parameter]
            values = [point.value for point in points]
            times = np.array([point.lap_time_s for point in points])
            best = result.history[-1]
            style = {"color": colors[result.vehicle.id], "markeredgecolor": "white"}
            axes.plot(
                values,
                times - best,
                linewidth=1.8,
                color=colors[result.vehicle.id],
                label=names[result.vehicle.id],
            )
            axes.plot(result.setup[parameter], 0.0, "o", markersize=8, mew=1.5, **style)
        _style(axes, title, y="Temps perdu (s)" if axes is panels[0] else "")
    gains = panels[3]
    labels = [names[result.vehicle.id] for result in results]
    values = [result.gain_s for result in results]
    gains.barh(labels, values, height=0.45, color=[colors[r.vehicle.id] for r in results])
    for index, value in enumerate(values):
        gains.text(value, index, f" {value:.2f}", va="center", fontsize=8, color=_INK)
    gains.set_xlim(0, 1.3 * max(values))
    gains.invert_yaxis()
    _style(gains, "Gain sur le réglage initial", x="s")
    gains.grid(visible=False, axis="y")
    _legend(figure, panels[0])
    return figure
