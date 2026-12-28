"""Sessions and analyses of the phase 03, exported, then the figures drawn from these files alone.

``data`` drives the sessions and writes the exports of CHRONO in ``outputs/phase_03``, which is not
in the repository. ``figures`` only reads these files and ``reports/benchmarks/phase_03``.

Usage: ``uv run --extra plots python scripts/race_study.py data|figures`` (about a minute each).
"""

from __future__ import annotations

import csv
import json
import os
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from chrono import (
    CarEntry,
    MultiCarSimulation,
    analyze_session,
    compare_many,
    explain_session,
    load_driver,
    load_track,
    load_vehicle,
    optimize_trajectory,
    simulate_lap,
    simulate_session,
)
from chrono.analysis.corners import CornerMetrics, corner_metrics
from chrono.telemetry.trace import LapTrace, lap_trace
from chrono.tracks.layout import TrackLayout
from chrono.trajectories.files import load_path

ROOT = Path(__file__).parents[1]
DATA, FIGURES = ROOT / "outputs" / "phase_03", ROOT / "reports" / "figures" / "phase_03"
MEASURES = ROOT / "reports" / "benchmarks" / "phase_03"
TRACK, VEHICLE, LAPS = "technical", "touring_race", 25
DRIVERS = {"cautious": "Prudent", "attacker": "Attaquant", "erratic": "Irrégulier"}
SEEDS = {"cautious": 11, "attacker": 22, "erratic": 33}

# Data -----------------------------------------------------------------------------------------


def _session(name: str) -> None:
    session = simulate_session(
        load_vehicle(VEHICLE), load_track(TRACK), load_driver(name), laps=LAPS, seed=SEEDS[name]
    )
    session.export(DATA / name, telemetry="all")
    analyze_session(session, reference="engine").export(DATA / name / "analysis")


def _causes(name: str) -> None:
    session = simulate_session(
        load_vehicle(VEHICLE), load_track(TRACK), load_driver(name), laps=12, seed=SEEDS[name]
    )
    explain_session(session, workers=4).export(DATA / f"causes_{name}")


def _line(objective: str) -> None:
    result = optimize_trajectory(load_vehicle(VEHICLE), load_track(TRACK), objective)
    result.export(DATA / f"line_{objective}")


def _cars(_: str) -> None:
    track = load_track(TRACK)
    entries = [
        CarEntry(load_vehicle("prototype"), track, load_driver("cautious"), id="prototype", seed=1),
        CarEntry(load_vehicle(VEHICLE), track, load_driver("attacker"), id="touring", seed=2),
        CarEntry(load_vehicle(VEHICLE), track, load_driver("cautious"), id="touring_b", seed=3),
        CarEntry(load_vehicle("club_sport"), track, load_driver("erratic"), id="club", seed=4),
    ]
    MultiCarSimulation(entries, laps=4).run().export(DATA / "cars")


def data() -> None:
    simulate_lap(load_vehicle(VEHICLE), load_track(TRACK)).export(DATA / "engine")
    jobs: list[tuple[Callable[[str], None], str]] = [(_line, "lap_time"), (_line, "curvature")]
    jobs += [(_session, name) for name in DRIVERS] + [(_causes, name) for name in DRIVERS]
    jobs.append((_cars, ""))
    # The counterfactual analyses start processes themselves: they need an executor of their own.
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for future in [pool.submit(work, name) for work, name in jobs]:
            future.result()
    laps = [_best_file(name) for name in DRIVERS]
    compare_many(laps, DATA / "engine").export(DATA / "comparison")


def _best_file(name: str) -> Path:
    """Fastest valid lap of a session, from its table."""
    rows = [row for row in read_table(DATA / name / "laps.csv") if row["valid"] == "1"]
    best = min(rows, key=lambda row: float(row["lap_time_s"]))
    return DATA / name / f"lap_{int(best['lap']):03d}.csv"


# Reading --------------------------------------------------------------------------------------


def read_table(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def numbers(rows: list[dict[str, str]], name: str) -> np.ndarray:
    return np.array([float(row[name]) if row[name] else np.nan for row in rows])


def session_traces(name: str) -> list[LapTrace]:
    rows = [row for row in read_table(DATA / name / "laps.csv") if row["valid"] == "1"]
    return [lap_trace(DATA / name / f"lap_{int(row['lap']):03d}.csv") for row in rows]


# Figures --------------------------------------------------------------------------------------


def figures() -> None:
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    from chrono.validation.plots import _COLORS, _GRID, _INK, _KMH, _MUTED, _figure, _style

    FIGURES.mkdir(parents=True, exist_ok=True)
    color = dict(zip(DRIVERS, _COLORS, strict=True))
    engine = lap_trace(DATA / "engine")
    layout = engine.context.layout
    assert layout is not None  # noqa: S101
    lap = read_table(DATA / "engine" / "telemetry.csv")
    x, y, along = (numbers(lap, name) for name in ("x_m", "y_m", "track_distance_m"))
    best = {name: lap_trace(_best_file(name)) for name in DRIVERS}

    def save(figure: Figure, name: str) -> None:
        figure.savefig(FIGURES / f"{name}.png")
        print(FIGURES / f"{name}.png")

    def legend(figure: Figure, handles: list[Any], count: int | None = None) -> None:
        figure.legend(
            handles=handles,
            loc="outside lower left",
            ncols=count or len(handles),
            frameon=False,
            fontsize=8,
            labelcolor=_INK,
        )

    def lines(names: dict[str, str]) -> list[Any]:
        return [Line2D([], [], color=color[k], lw=2, label=v) for k, v in names.items()]

    def place(position: float) -> tuple[float, float]:
        return float(np.interp(position, along, x)), float(np.interp(position, along, y))

    def outward(position: float, distance: float) -> tuple[float, float]:
        """Point beside the track, on the side opposite to the centre of the loop."""
        px, py = place(position)
        qx, qy = place((position + 1.0) % layout.length_m)
        nx, ny = -(qy - py), qx - px
        size = float(np.hypot(nx, ny)) or 1.0
        side = 1.0 if nx * (px - x.mean()) + ny * (py - y.mean()) > 0 else -1.0
        return px + side * distance * nx / size, py + side * distance * ny / size

    def ticks_at_corners(axes: Any) -> None:
        for corner in layout.corners:
            axes.axvspan(corner.start_m, corner.start_m + corner.length_m, color="#f3f3f3", lw=0)
            axes.text(
                corner.apex_m,
                1.0,
                f"T{corner.number}",
                transform=axes.get_xaxis_transform(),
                ha="center",
                va="bottom",
                fontsize=7,
                color=_MUTED,
            )

    # 1. Sectors.
    figure = _figure(7, 5, "Circuit technique : les trois secteurs")
    axes = figure.subplots()
    for sector, tint in zip(layout.sectors, _COLORS, strict=True):
        inside = (along >= sector.start_m) & (along <= sector.end_m)
        axes.plot(x[inside], y[inside], color=tint, lw=3.5, solid_capstyle="butt")
        middle = 0.5 * (sector.start_m + sector.end_m)
        axes.text(
            *outward(middle, 55.0),
            f"S{sector.number}\n{sector.end_m - sector.start_m:.0f} m",
            ha="center",
            va="center",
            fontsize=9,
            color=_INK,
        )
        axes.plot(*place(sector.start_m), "o", color=_INK, ms=8, mec="white", mew=2)
    axes.set_aspect("equal")
    axes.margins(0.12, 0.22)
    _style(axes, "Points : lignes de chronométrage ; la ligne de départ ouvre S1", "m", "m")
    save(figure, "sectors")

    # 2. Corners.
    figure = _figure(7, 5, "Circuit technique : virages détectés par la géométrie")
    axes = figure.subplots()
    axes.plot(x, y, color="#c4c4c4", lw=3)
    for corner in layout.corners:
        inside = (along >= corner.start_m) & (along <= corner.start_m + corner.length_m)
        axes.plot(x[inside], y[inside], color=_COLORS[0], lw=3.5, solid_capstyle="butt")
        axes.plot(*place(corner.apex_m), "o", color=_COLORS[1], ms=8, mec="white", mew=2)
        axes.text(
            *outward(corner.apex_m, 42.0),
            f"{corner.name.removeprefix('Virage ')}\n{abs(corner.angle_deg):.0f}°",
            ha="center",
            va="center",
            fontsize=8,
            color=_INK,
        )
    axes.set_aspect("equal")
    axes.margins(0.12)
    _style(axes, "", "m", "m")
    legend(
        figure,
        [
            Line2D([], [], color=_COLORS[0], lw=3.5, label="virage"),
            Line2D([], [], color="#c4c4c4", lw=3, label="ligne droite"),
            Line2D([], [], color=_COLORS[1], marker="o", ls="", ms=8, label="point de corde"),
        ],
    )
    save(figure, "corners")

    # 3. Trajectories.
    figure = _figure(10, 4.6, "Lignes calculées et ligne d'un pilote")
    left, right = figure.subplots(1, 2, width_ratios=[1, 1.35])
    paths = {
        "axe du circuit": (load_track(TRACK), _MUTED, 1.2),
        "courbure minimale": (_trajectory("line_curvature"), _COLORS[0], 1.8),
        "temps minimal": (_trajectory("line_lap_time"), _COLORS[1], 1.8),
    }
    zone = layout.corners[2]
    handles = []
    for label, (path, tint, width) in paths.items():
        mesh = path.mesh(1.0)
        dashes = (0, (5, 3)) if path.id == TRACK else "-"
        left.plot(mesh.x_m, mesh.y_m, color=tint, lw=width, ls=dashes)
        order = np.argsort(mesh.track_distance_m)
        right.plot(
            mesh.track_distance_m[order],
            mesh.lateral_offset_m[order],
            color=tint,
            lw=width,
            ls=dashes,
        )
        handles.append(Line2D([], [], color=tint, lw=width, ls=dashes, label=label))
    driven = best["erratic"]
    right.plot(driven.position_m, driven.lateral_offset_m, color=_COLORS[2], lw=1.8)
    handles.append(Line2D([], [], color=_COLORS[2], lw=1.8, label="pilote irrégulier, sur l'axe"))
    handles.append(Line2D([], [], color="#9a9a9a", lw=1, label="bords de la piste"))
    axis = load_track(TRACK).mesh(1.0)
    for side in (-0.5, 0.5):
        shift = side * (load_track(TRACK).width_m or 0.0)
        left.plot(
            axis.x_m - shift * np.sin(axis.heading_rad),
            axis.y_m + shift * np.cos(axis.heading_rad),
            color="#9a9a9a",
            lw=1,
        )
    px, py = place(zone.apex_m)
    left.set_xlim(px - 60, px + 60)
    left.set_ylim(py - 60, py + 60)
    left.set_aspect("equal", adjustable="box")
    _style(left, f"{zone.name}, vu de dessus", "m", "m")
    ticks_at_corners(right)
    _style(right, "Écart latéral à l'axe, positif à gauche\n", "Position le long de l'axe (m)", "m")
    legend(figure, handles)
    save(figure, "trajectories")

    # 4 and 5. Cumulated gap and speed.
    figure = _figure(10, 6.4, "Meilleur tour de chaque pilote, face au moteur")
    gap, speed = figure.subplots(2, 1, sharex=True, height_ratios=[2, 3])
    deltas = read_table(DATA / "comparison" / "deltas.csv")
    at = numbers(deltas, next(iter(deltas[0])))
    # One column of time and one of speed for each lap, in the order given to the comparison.
    for (name, trace), column in zip(best.items(), list(deltas[0])[1::2], strict=True):
        values = numbers(deltas, column)
        gap.plot(at, values, color=color[name], lw=1.8)
        gap.annotate(
            f"{values[-1]:+.2f} s",
            (at[-1], values[-1]),
            xytext=(4, 0),
            textcoords="offset points",
            fontsize=8,
            color=_INK,
            va="center",
        )
        speed.plot(trace.position_m, trace.speed_mps * _KMH, color=color[name], lw=1.5)
    speed.plot(engine.position_m, engine.speed_mps * _KMH, color=_INK, lw=1, ls=(0, (4, 2)))
    ticks_at_corners(gap)
    ticks_at_corners(speed)
    _style(gap, "Écart cumulé : la courbe monte quand le pilote perd du temps\n", y="s")
    _style(speed, "Vitesse\n", "Position le long de l'axe (m)", "km/h")
    extra = Line2D([], [], color=_INK, lw=1, ls=(0, (4, 2)), label="Moteur (pilote parfait)")
    legend(figure, [*lines(DRIVERS), extra])
    save(figure, "gap_and_speed")

    # 6. Braking points.
    perfect = corner_metrics(engine, layout)
    laps = {
        name: [corner_metrics(trace, layout) for trace in session_traces(name)] for name in DRIVERS
    }
    braked = [metrics.corner for metrics in perfect if metrics.braking]
    figure = _figure(10, 4, "Points de freinage face au moteur")
    axes = figure.subplots()
    for shift, name in zip((-0.24, 0.0, 0.24), DRIVERS, strict=True):
        for rank, number in enumerate(braked):
            gaps = _braking_gaps(laps[name], perfect[number - 1], layout, number)
            if not len(gaps):
                continue
            low, middle, high = np.percentile(gaps, [5, 50, 95])
            axes.plot([rank + shift] * 2, [low, high], color=color[name], lw=2)
            axes.plot(rank + shift, middle, "o", color=color[name], ms=8, mec="white", mew=1.5)
    axes.axhline(0, color=_INK, lw=1)
    axes.set_xticks(range(len(braked)), [f"T{number}" for number in braked])
    _style(
        axes,
        "Médiane et quantiles 5 et 95 % des tours valides ; négatif : freine avant le moteur",
        y="m",
    )
    axes.grid(axis="x", visible=False)
    legend(figure, lines(DRIVERS))
    save(figure, "braking_points")

    # 7. Gains and losses by sector.
    figure = _figure(10, 3.8, "Temps perdu par secteur, moyenne des tours valides")
    axes = figure.subplots()
    for shift, name in zip((-0.27, 0.0, 0.27), DRIVERS, strict=True):
        parts = [
            r for r in read_table(DATA / name / "analysis" / "parts.csv") if r["kind"] == "sector"
        ]
        lost = numbers(parts, "mean_s") - numbers(parts, "reference_s")
        bars = axes.bar(np.arange(len(lost)) + shift, lost, 0.25, color=color[name])
        axes.bar_label(bars, fmt="%+.2f", fontsize=8, color=_INK, padding=2)
    axes.axhline(0, color=_INK, lw=1)
    axes.set_xticks(range(len(layout.sectors)), [f"Secteur {s.number}" for s in layout.sectors])
    _style(axes, "", y="s, face au moteur")
    axes.grid(axis="x", visible=False)
    axes.margins(y=0.15)
    legend(figure, lines(DRIVERS))
    save(figure, "sector_losses")

    # 8. Counterfactual causes.
    figure = _figure(10, 4.4, "Temps gagné quand une seule imperfection est retirée")
    for axes, (name, title) in zip(
        figure.subplots(1, 3, sharey=True, sharex=True), DRIVERS.items(), strict=True
    ):
        found = json.loads(
            (DATA / f"causes_{name}" / "counterfactual.json").read_text(encoding="utf-8")
        )
        effects = found["effects"]
        for rank, effect in enumerate(effects):
            if not effect["present"] or effect["gain"] is None:
                axes.text(0.02, rank, "absente", fontsize=7, color=_MUTED, va="center")
                continue
            axes.barh(rank, effect["gain"]["mean"], 0.55, color=color[name])
            count = effect["gain"]["count"]
            if effect["gain"]["mean"] == 0.0:
                axes.text(0.02, rank, "sans effet ici", fontsize=7, color=_MUTED, va="center")
            elif count < 5:
                # Too few laps stay valid in both sessions for the bar to say much.
                axes.annotate(
                    f"{count} tour{'s' if count > 1 else ''} seulement",
                    (effect["gain"]["mean"], rank),
                    xytext=(4, 0),
                    textcoords="offset points",
                    fontsize=7,
                    color=_MUTED,
                    va="center",
                )
            interval = effect["gain"]["mean_interval"]
            if interval:
                axes.plot([interval["low"], interval["high"]], [rank, rank], color=_INK, lw=1.2)
        axes.axvline(0, color=_INK, lw=1)
        total = found["total"]["mean"] if found["total"] else float("nan")
        _style(axes, f"{title} : écart total {total:.2f} s", "s par tour")
        axes.set_yticks(range(len(effects)), [_short(e["name"]) for e in effects])
        axes.grid(axis="y", visible=False)
    axes.invert_yaxis()
    figure.supxlabel(
        "Trait noir : intervalle de confiance à 95 %. Les barres ne s'additionnent pas : les "
        "imperfections interagissent.",
        fontsize=8,
        color=_MUTED,
    )
    save(figure, "causes")

    # 9 and 10. Distribution and evolution of the lap times.
    figure = _figure(10, 4.4, f"Sessions de {LAPS} tours")
    left, right = figure.subplots(1, 2, width_ratios=[1, 1.6], sharey=True)
    generator = np.random.default_rng(0)
    for rank, name in enumerate(DRIVERS):
        rows = read_table(DATA / name / "laps.csv")
        valid = np.array([row["valid"] == "1" for row in rows])
        times, number = numbers(rows, "lap_time_s"), numbers(rows, "lap")
        spread = rank + generator.uniform(-0.12, 0.12, valid.sum())
        left.plot(spread, times[valid], "o", color=color[name], ms=5, alpha=0.6, mec="none")
        low, middle, high = np.percentile(times[valid], [25, 50, 75])
        left.plot([rank + 0.28] * 2, [low, high], color=_INK, lw=2)
        left.plot(rank + 0.28, middle, "o", color=_INK, ms=7, mec="white", mew=1.5)
        right.plot(number, np.where(valid, times, np.nan), "-o", color=color[name], ms=4, lw=1.3)
        done = ~valid & np.isfinite(times)
        right.plot(number[done], times[done], "x", color=color[name], ms=7, mew=2)
    left.set_xticks(range(3), DRIVERS.values())
    _style(left, "Tours valides ; en noir, médiane et quartiles", y="s")
    left.grid(axis="x", visible=False)
    _style(right, "Évolution ; croix : tour non valable", "Tour")
    legend(figure, lines(DRIVERS))
    save(figure, "lap_times")

    _cars_figure(save, legend, x, y, layout, _COLORS)
    _external_figures(save, legend, _COLORS)
    del _GRID


def _trajectory(name: str) -> Any:
    return load_path(DATA / name / "trajectory.json")


def _short(name: str) -> str:
    return name[0].upper() + name[1:]


def _braking_gaps(
    laps: list[tuple[CornerMetrics, ...]], engine: CornerMetrics, layout: TrackLayout, number: int
) -> np.ndarray:
    """Distance between the braking point of each lap and the one of the engine."""
    assert engine.braking is not None  # noqa: S101
    starts = [lap[number - 1].braking for lap in laps]
    half = 0.5 * layout.length_m
    return np.array(
        [
            (braking.start_m - engine.braking.start_m + half) % layout.length_m - half
            for braking in starts
            if braking
        ]
    )


def _cars_figure(
    save: Callable[..., None],
    legend: Callable[..., None],
    x: np.ndarray,
    y: np.ndarray,
    layout: TrackLayout,
    colors: tuple[str, ...],
) -> None:
    """Several cars on one clock: where they are, and how far behind the first one."""
    from matplotlib.lines import Line2D

    from chrono.validation.plots import _INK, _figure, _style

    rows = read_table(DATA / "cars" / "positions.csv")
    names = {
        "prototype": "Prototype, prudent",
        "touring": "Tourisme, attaquant",
        "touring_b": "Tourisme, prudent",
        "club": "Petite sportive, irrégulier",
    }
    tints = dict(zip(names, (*colors, _INK), strict=True))
    cars = {name: [row for row in rows if row["car"] == name] for name in names}
    end = min(float(car[-1]["time_s"]) for car in cars.values())
    figure = _figure(10, 4.6, "Quatre voitures sur une horloge commune, sans interaction")
    left, right = figure.subplots(1, 2, width_ratios=[1, 1.3])
    left.plot(x, y, color="#c4c4c4", lw=3)
    snapshot, marks = 100.0, dict(zip(names, "osD^", strict=True))
    clock = np.arange(0.0, end, 0.5)
    progress = {
        name: np.interp(clock, numbers(car, "time_s"), numbers(car, "progress_m"))
        for name, car in cars.items()
    }
    for name, car in cars.items():
        times = numbers(car, "time_s")
        px, py = (float(np.interp(snapshot, times, numbers(car, k))) for k in ("x_m", "y_m"))
        left.plot(px, py, marks[name], color=tints[name], ms=10, mec="white", mew=2)
        behind = progress[name] - progress["touring"]
        right.plot(clock, behind, color=tints[name], lw=1.8)
    right.axvline(snapshot, color=_INK, lw=1, ls=(0, (4, 2)))
    left.set_aspect("equal")
    _style(left, f"Positions à t = {snapshot:.0f} s", "m", "m")
    _style(
        right, "Avance sur la voiture de tourisme de l'attaquant", "Temps commun (s)", "m de piste"
    )
    right.axhline(-layout.length_m, color="#c4c4c4", lw=1)
    right.annotate(
        "un tour de retard",
        (0, -layout.length_m),
        xytext=(2, 4),
        textcoords="offset points",
        fontsize=8,
        color=_INK,
    )
    legend(
        figure,
        [
            Line2D([], [], color=tints[k], marker=marks[k], ms=7, lw=1.8, label=v)
            for k, v in names.items()
        ],
    )
    save(figure, "cars")


def _external_figures(
    save: Callable[..., None], legend: Callable[..., None], colors: tuple[str, ...]
) -> None:
    """The engine against the laps measured at Laguna Seca, from the tables of the study."""
    from matplotlib.lines import Line2D

    from chrono.validation.plots import _INK, _KMH, _MUTED, _figure, _style

    profile = read_table(MEASURES / "external_profile.csv")
    share = 100.0 * numbers(profile, "share")
    corners = [
        r for r in read_table(MEASURES / "external_corners.csv") if r["role"] == "evaluation"
    ]
    figure = _figure(10, 7, "Mesures réelles et moteur : Corvette Grand Sport 1963, Laguna Seca")
    top, bottom = figure.subplots(2, 1, height_ratios=[3, 2])
    kinds = {
        "measured": ("mesure (pilote 2)", _INK),
        "engine": ("moteur, sol plat", colors[0]),
        "relief": ("diagnostic avec relief, hors moteur", colors[1]),
    }
    for kind, (_, tint) in kinds.items():
        top.plot(share, numbers(profile, f"{kind}_mps") * _KMH, color=tint, lw=1.6)
    _style(top, "Vitesse, meilleur tour du pilote 2", "Position dans le tour (%)", "km/h")
    ranks = sorted({int(row["corner"]) for row in corners})
    for shift, (kind, (_, tint)) in zip((-0.2, 0.0, 0.2), kinds.items(), strict=True):
        means = [
            _KMH * np.mean([float(r[f"{kind}_min_mps"]) for r in corners if int(r["corner"]) == n])
            for n in ranks
        ]
        bottom.plot(np.array(ranks) + shift, means, "o", color=tint, ms=8, mec="white", mew=1.5)
    bottom.set_xticks(ranks, [f"V{n}" for n in ranks])
    _style(bottom, "Vitesse minimale par virage, moyenne des tours du pilote 2", y="km/h")
    bottom.set_xlabel("Virages détectés, dans l'ordre du tour", fontsize=8, color=_MUTED)
    legend(
        figure, [Line2D([], [], color=c, marker="o", lw=1.6, label=t) for t, c in kinds.values()]
    )
    save(figure, "external_validation")


def main() -> None:
    steps = {"data": data, "figures": figures}
    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        raise SystemExit(__doc__)
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ.setdefault(variable, "1")
    steps[sys.argv[1]]()


if __name__ == "__main__":
    main()
