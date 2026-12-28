"""Compare two downforce levels of the prototype, then export the fastest lap.

Usage: ``uv run python examples/compare_setups.py``
"""

from chrono import load_track, load_vehicle, simulate_lap

prototype = load_vehicle("prototype")
low_downforce = prototype.with_overrides(
    {"aerodynamics.downforce_coefficient": 1.4, "aerodynamics.drag_coefficient": 0.42}
)

for track_name in ("technical", "fast"):
    track = load_track(track_name)
    results = {
        "appui élevé": simulate_lap(prototype, track),
        "appui réduit": simulate_lap(low_downforce, track),
    }
    for setup, result in results.items():
        print(
            f"{track.name:<10} {setup:<13} {result.lap_time_s:7.3f} s   "
            f"{3.6 * result.max_speed_mps:5.1f} km/h au plus"
        )
    fastest = min(results.values(), key=lambda result: result.lap_time_s)
    fastest.export(f"outputs/compare_setups/{track_name}")
