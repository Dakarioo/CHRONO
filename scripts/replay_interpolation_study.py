"""How far from the engine are the positions that CHRONO Replay shows between two records?

    uv run python scripts/replay_interpolation_study.py       # under a minute

The same races are run twice, recorded every 0.01 s and every 0.1 s: the recording changes nothing
to the race. Each way of filling the 0.1 s is then compared with the records at 0.01 s. The viewer
uses the last one, in ``replay/src/rendering/pose.ts``.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np

from chrono.multicar.frame import TrackFrame
from chrono.racing import RaceResult, load_race, race_from_dict
from chrono.tracks.geometry import FloatArray

RACES = (("sprint", 2), ("full_race", 1), ("overtake", 2), ("queue", 1))
Errors = dict[str, FloatArray]


def run(name: str, laps: int, sampling_s: float) -> RaceResult:
    config = load_race(name).to_dict() | {"laps": laps}
    config["settings"] = config["settings"] | {"sampling_s": sampling_s}
    return race_from_dict(config).run()


def study(name: str, laps: int) -> tuple[str, int, Errors]:
    fine, coarse = run(name, laps, 0.01), run(name, laps, 0.1)
    frame = TrackFrame(fine.cars.track)
    found: dict[str, list[FloatArray]] = {}
    for car in fine.names:
        true, records = fine.positions(car), coarse.positions(car)
        same = np.searchsorted(true["time_s"], records["time_s"] - 1e-6)
        if not np.array_equal(true["x_m"][same], records["x_m"]):
            raise SystemExit(f"{name} : l'enregistrement a changé la course")
        for method, error in errors(frame, true, records).items():
            found.setdefault(method, []).append(error)
    merged = {method: np.concatenate(parts) for method, parts in found.items()}
    return f"{name}, {laps} tours", len(fine.names), merged


def errors(
    frame: TrackFrame, true: dict[str, FloatArray], records: dict[str, FloatArray]
) -> Errors:
    """Distance (m) and angle (deg) to the engine at each instant recorded every 0.01 s."""
    time, times = true["time_s"], records["time_s"]
    k = np.clip(np.searchsorted(times, time, side="right") - 1, 0, len(times) - 2)
    share = np.clip((time - times[k]) / (times[k + 1] - times[k]), 0.0, 1.0)

    def line(column: str, part: FloatArray = share) -> FloatArray:
        values = records[column]
        return values[k] + part * (values[k + 1] - values[k])

    def away(x: FloatArray, y: FloatArray) -> FloatArray:
        return np.hypot(x - true["x_m"], y - true["y_m"])

    # Constant acceleration between two records: share of the way, from the two speeds.
    before, after = records["speed_mps"][k], records["speed_mps"][k + 1]
    mean = 0.5 * (before + after)
    moving = mean > 1e-9
    way = np.where(
        moving,
        (before * share + 0.5 * (after - before) * share**2) / np.where(moving, mean, 1.0),
        share,
    )
    lateral, heading = line("lateral_offset_m"), records["heading_rad"]
    turn = np.angle(np.exp(1j * (heading[k + 1] - heading[k])))
    angle = np.angle(np.exp(1j * (heading[k] + share * turn - true["heading_rad"])))
    return {
        "x et y, en ligne droite (m)": away(line("x_m"), line("y_m")),
        "le long de l'axe, à vitesse constante (m)": away(
            *frame.point(line("progress_m"), lateral)
        ),
        "le long de l'axe, avec les vitesses (m)": away(
            *frame.point(line("progress_m", way), lateral)
        ),
        "cap, par l'arc le plus court (degrés)": np.degrees(np.abs(angle)),
    }


def main() -> None:
    with ProcessPoolExecutor(max_workers=len(RACES)) as pool:
        for label, cars, found in pool.map(study, *zip(*RACES, strict=True)):
            count = len(next(iter(found.values())))
            print(f"\n{label}, {cars} voitures, {count} positions")
            for method, error in found.items():
                print(
                    f"  {method:42s} moyenne {error.mean():.5f}  "
                    f"99 % sous {np.quantile(error, 0.99):.5f}  maximum {error.max():.5f}"
                )


if __name__ == "__main__":
    main()
