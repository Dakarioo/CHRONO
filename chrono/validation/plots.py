"""Static figures for the analysis and the documentation. Requires the ``plots`` extra.

The figures are built without ``pyplot``, so importing this module changes no global state.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from matplotlib.figure import Figure

from chrono.telemetry import LapResult
from chrono.tracks import Track
from chrono.validation.benchmark import BenchmarkRow, ConvergenceRow

_INK, _MUTED, _GRID = "#191919", "#666666", "#e3e3e3"
#: Categorical colours checked for colour-vision deficiencies; one per vehicle, never by rank.
_COLORS = ("#257de0", "#f47230", "#00b894")
_KMH = 3.6


def vehicle_colors(vehicles: Sequence[str]) -> dict[str, str]:
    """Fixed colour of each vehicle, at most three."""
    return dict(zip(vehicles, _COLORS, strict=False))


def _figure(width: float, height: float, title: str) -> Figure:
    figure = Figure(figsize=(width, height), dpi=130, layout="constrained", facecolor="white")
    figure.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=_INK)
    return figure


def _style(axes: Any, title: str = "", x: str = "", y: str = "") -> None:
    axes.set_title(title, loc="left", fontsize=9, color=_INK)
    axes.set_xlabel(x, fontsize=8, color=_MUTED)
    axes.set_ylabel(y, fontsize=8, color=_MUTED)
    axes.tick_params(labelsize=8, colors=_MUTED, length=0)
    axes.grid(color=_GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in axes.spines.values():
        side.set_visible(False)


def _legend(figure: Figure, axes: Any) -> None:
    handles, labels = axes.get_legend_handles_labels()
    figure.legend(
        handles,
        labels,
        loc="outside lower left",
        ncols=len(labels),
        frameon=False,
        fontsize=8,
        labelcolor=_INK,
    )


def plot_tracks(tracks: Sequence[Track]) -> Figure:
    """Shape of each track, with its start line and direction."""
    figure = _figure(11, 4, "Géométrie des circuits (repère local, en mètres)")
    for axes, track in zip(figure.subplots(1, len(tracks), squeeze=False)[0], tracks, strict=True):
        mesh = track.mesh(1.0)
        x, y = [*mesh.x_m, mesh.x_m[0]], [*mesh.y_m, mesh.y_m[0]]
        axes.plot(x, y, color=_COLORS[0], linewidth=2, solid_capstyle="round")
        axes.plot(x[0], y[0], "o", color=_INK, markersize=8, markeredgecolor="white", mew=2)
        reach = 0.09 * max(max(x) - min(x), max(y) - min(y))
        heading = mesh.heading_rad[0]
        axes.annotate(
            "",
            (x[0] + reach * math.cos(heading), y[0] + reach * math.sin(heading)),
            (x[0], y[0]),
            arrowprops={"arrowstyle": "->", "color": _INK, "linewidth": 1.5},
        )
        axes.set_aspect("equal", adjustable="datalim")
        _style(axes, f"{track.name}, {track.length_m:.0f} m")
    figure.supxlabel(
        "Point et flèche : ligne de départ et sens de parcours", fontsize=8, color=_MUTED
    )
    return figure


def plot_curvature(tracks: Sequence[Track]) -> Figure:
    """Curvature along each lap."""
    figure = _figure(9, 6, "Courbure de la trajectoire (positive à gauche)")
    for axes, track in zip(
        figure.subplots(len(tracks), 1, squeeze=False)[:, 0], tracks, strict=True
    ):
        mesh = track.mesh(0.5)
        axes.plot(mesh.distance_m, mesh.curvature_1pm, color=_COLORS[0], linewidth=1.5)
        _style(axes, track.name, y="1/m")
    axes.set_xlabel("Distance (m)", fontsize=8, color=_MUTED)
    return figure


def plot_profiles(results: Sequence[LapResult]) -> Figure:
    """Speed and longitudinal acceleration of several vehicles on the same track."""
    figure = _figure(9, 5.5, f"Profils sur le circuit {results[0].track.name}")
    speed, acceleration = figure.subplots(2, 1, sharex=True, height_ratios=[3, 2])
    colors = vehicle_colors([result.vehicle.id for result in results])
    for result in results:
        style = {"color": colors[result.vehicle.id], "label": result.vehicle.name, "linewidth": 1.8}
        distance = result.telemetry["distance_m"]
        speed.plot(distance, result.telemetry["speed_mps"] * _KMH, **style)
        acceleration.step(
            distance, result.telemetry["longitudinal_acceleration_mps2"], where="post", **style
        )
    _style(speed, "Vitesse", y="km/h")
    speed.set_ylim(bottom=0)
    _style(acceleration, "Accélération longitudinale", x="Distance (m)", y="m/s²")
    _legend(figure, speed)
    return figure


def plot_lap_times(rows: Sequence[BenchmarkRow], names: Mapping[str, str]) -> Figure:
    """Lap time of every vehicle, one panel per track."""
    tracks = list(dict.fromkeys(row.track for row in rows))
    figure = _figure(11, 2.4, "Temps au tour simulés (modèle non validé sur des mesures réelles)")
    for axes, track in zip(figure.subplots(1, len(tracks), squeeze=False)[0], tracks, strict=True):
        selection = [row for row in rows if row.track == track]
        labels = [names[row.vehicle] for row in selection]
        values = [row.lap_time_s for row in selection]
        axes.barh(labels, values, height=0.45, color=_COLORS[0])
        for index, value in enumerate(values):
            axes.text(value, index, f" {value:.2f}", va="center", fontsize=8, color=_INK)
        axes.set_xlim(0, 1.18 * max(values))
        axes.invert_yaxis()
        _style(axes, names[track], x="secondes")
        axes.grid(visible=False, axis="y")
    return figure


def plot_convergence(rows: Sequence[ConvergenceRow], names: Mapping[str, str]) -> Figure:
    """Distance to the lap time on the finest mesh, one panel per track."""
    tracks = list(dict.fromkeys(row.track for row in rows))
    colors = vehicle_colors(list(dict.fromkeys(row.vehicle for row in rows)))
    figure = _figure(11, 3.6, "Écart du temps au tour avec le maillage de référence")
    panels = figure.subplots(1, len(tracks), squeeze=False, sharey=True)[0]
    for axes, track in zip(panels, tracks, strict=True):
        for vehicle, color in colors.items():
            points = [row for row in rows if row.track == track and row.vehicle == vehicle]
            axes.plot(
                [row.step_m for row in points],
                [100 * row.relative_difference for row in points],
                color=color,
                label=names[vehicle],
                linewidth=2,
                marker="o",
                markersize=7,
                markeredgecolor="white",
            )
        axes.set_xscale("log", base=2)
        steps = sorted({row.step_m for row in rows})
        axes.set_xticks(steps, [f"{step:g}" for step in steps])
        _style(axes, names[track], x="Pas (m)", y="%" if axes is panels[0] else "")
    _legend(figure, panels[0])
    return figure
