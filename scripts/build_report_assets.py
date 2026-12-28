"""Run the benchmark and the mesh study, then write the tables and figures of ``reports/``.

Usage: ``uv run --extra plots python scripts/build_report_assets.py``
"""

from __future__ import annotations

import platform
import time
from pathlib import Path

from chrono import __version__, list_tracks, load_track, load_vehicle, simulate_lap
from chrono._version import PHYSICS_MODEL_VERSION
from chrono.cli import format_lap_time
from chrono.validation import plots, run_analytic_checks, run_benchmark, run_convergence
from chrono.validation.benchmark import REFERENCE_STEP, write_rows

REPORTS = Path(__file__).parents[1] / "reports"
VEHICLES = ("club_sport", "touring_race", "prototype")


def main() -> None:
    started = time.perf_counter()
    vehicles = [load_vehicle(name) for name in VEHICLES]
    tracks = [load_track(name) for name in list_tracks()]
    names = {item.id: item.name for item in [*vehicles, *tracks]}
    benchmark = run_benchmark(vehicles, tracks)
    convergence = run_convergence(vehicles, tracks)
    write_rows(REPORTS / "benchmarks" / "benchmark.csv", benchmark)
    write_rows(REPORTS / "benchmarks" / "convergence.csv", convergence)

    lines = [
        "# Résultats générés",
        "",
        "Fichier produit par `scripts/build_report_assets.py`. Ne pas le modifier à la main.",
        "",
        f"CHRONO {__version__}, modèle physique {PHYSICS_MODEL_VERSION}, "
        f"Python {platform.python_version()}, {platform.system()} {platform.machine()}.",
        "",
        "Les temps sont ceux de véhicules fictifs dans un modèle simplifié, sans validation sur "
        "des mesures réelles.",
        "",
        "## Temps au tour",
        "",
        "| Circuit | Véhicule | Temps | Moyenne (km/h) | Max. (km/h) | Min. (km/h) | "
        "Écart de la relecture (s) | Calcul (s) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {names[r.track]} | {names[r.vehicle]} | {format_lap_time(r.lap_time_s)} | "
        f"{3.6 * r.average_speed_mps:.1f} | {3.6 * r.max_speed_mps:.1f} | "
        f"{3.6 * r.min_speed_mps:.1f} | {r.replay_difference_s:+.4f} | {r.compute_time_s:.3f} |"
        for r in benchmark
    ]
    steps = list(dict.fromkeys(row.step_m for row in convergence))
    lines += [
        "",
        "## Convergence du maillage",
        "",
        f"Écart relatif du temps au tour avec un maillage de {REFERENCE_STEP} m, selon le pas.",
        "",
        "| Circuit | Véhicule | " + " | ".join(f"{step:g} m" for step in steps) + " |",
        "| --- | --- |" + " ---: |" * len(steps),
    ]
    for track in tracks:
        for vehicle in vehicles:
            cells = [
                f"{100 * row.relative_difference:+.4f} %"
                for row in convergence
                if (row.track, row.vehicle) == (track.id, vehicle.id)
            ]
            lines.append(f"| {track.name} | {vehicle.name} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Comparaison aux solutions exactes (pas de 0,5 m)",
        "",
        "| Contrôle | Grandeur | Attendu | Calculé | Écart relatif | Tolérance |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {c.name} | {c.quantity} | {c.expected:.6f} | {c.computed:.6f} | "
        f"{c.relative_error:.1e} | {c.tolerance:.0e} |"
        for c in run_analytic_checks()
    ]
    text = "\n".join(lines) + "\n"
    (REPORTS / "benchmarks" / "RESULTS.md").write_text(text, encoding="utf-8", newline="\n")

    figures = {
        "tracks": plots.plot_tracks(tracks),
        "curvature": plots.plot_curvature(tracks),
        "lap_times": plots.plot_lap_times(benchmark, names),
        "convergence": plots.plot_convergence(convergence, names),
    }
    for track in tracks:
        results = [simulate_lap(vehicle, track) for vehicle in vehicles]
        figures[f"profile_{track.id}"] = plots.plot_profiles(results)
    (REPORTS / "figures").mkdir(parents=True, exist_ok=True)
    for name, figure in figures.items():
        # Without the software version, identical figures give identical files.
        figure.savefig(REPORTS / "figures" / f"{name}.png", metadata={"Software": None})
    print(
        f"{REPORTS} : tableaux et {len(figures)} figures en {time.perf_counter() - started:.0f} s"
    )


if __name__ == "__main__":
    main()
