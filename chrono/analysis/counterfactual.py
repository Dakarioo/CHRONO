"""What each imperfection of a driver costs, measured by driving the same laps without it.

The session is driven again with one imperfection neutralised, all the rest being identical: car,
line, conditions, number of laps and random draws. The gap between the two sessions, lap by lap, is
the effect of that imperfection **for this driver**.

* ``gain``: time recovered by neutralising one imperfection, the others being kept.
* ``alone``: time lost by a driver who only has this imperfection.
* ``total``: time recovered by neutralising all of them.
* ``residual``: ``total`` minus the sum of the gains. It is **not** shared out: the effects interact
  and do not add up. A driver who brakes late and reacts slowly loses more, or less, than the sum of
  both defects.

These effects answer another question than the decomposition by phase
(:func:`~chrono.analysis.corners.decompose`), which says where the time is lost and always adds up.
The two must not be added or compared term by term.

A lap only counts if it is valid in both sessions. Laps saved by the change are counted apart: no
time can be given to a lap that left the track.
"""

from __future__ import annotations

import csv
import dataclasses
import json
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np

from chrono._version import ANALYSIS_FORMAT_VERSION, __version__
from chrono.analysis.session import SessionData
from chrono.analysis.statistics import CONFIDENCE, Distribution, describe
from chrono.core.checks import check_number
from chrono.core.config import read_config
from chrono.core.errors import ConfigurationError, ExportError
from chrono.drivers.model import Driver
from chrono.drivers.session import SessionResult, simulate_session
from chrono.physics.environment import Environment
from chrono.simulation.settings import SimulationSettings
from chrono.telemetry.trace import read_layout
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import TrackLayout
from chrono.tracks.loader import load_track
from chrono.tracks.model import LapPath
from chrono.vehicles.model import Vehicle


@dataclass(frozen=True, slots=True)
class Dimension:
    """One imperfection, and the values of the driver that remove it."""

    id: str
    name: str
    perfect: tuple[tuple[str, float], ...]

    def affects(self, driver: Driver) -> bool:
        """Whether the driver has this imperfection."""
        return any(getattr(driver, name) != value for name, value in self.perfect)


DIMENSIONS = (
    Dimension("aimed_grip", "adhérence visée", (("grip_usage", 1.0),)),
    Dimension("variability", "variabilité de conduite", (("grip_variation", 0.0),)),
    Dimension(
        "braking_point",
        "point de freinage",
        (("braking_bias_s", 0.0), ("braking_precision_s", 0.0)),
    ),
    Dimension("reaction", "temps de réaction", (("reaction_time_s", 0.0),)),
    Dimension("commands", "progressivité des commandes", (("command_time_s", 0.0),)),
    Dimension("lateral", "précision latérale", (("lateral_precision_m", 0.0),)),
    Dimension("mistakes", "erreurs", (("mistake_probability", 0.0),)),
)
#: Only listed for the drivers who have it: it exists since the version 1.2 of the driver model.
_DRIFT = Dimension("pace", "variation lente du rythme", (("pace_variation", 0.0),))
ADDITIVITY_WARNING = (
    "les effets individuels interagissent : leur somme n'est pas l'écart total, et le résidu n'est "
    "attribué à aucune cause"
)


@dataclass(frozen=True, slots=True)
class CounterfactualEffect:
    """Effect of one imperfection, lap by lap."""

    dimension: str
    name: str
    #: Whether the driver has this imperfection. Otherwise nothing was simulated and all is zero.
    present: bool
    #: Time recovered per lap by neutralising it alone, ``None`` without any pair of valid laps.
    gain: Distribution | None
    #: Time lost per lap by a driver who has no other imperfection.
    alone: Distribution | None
    #: Mean recovered time in each corner and straight: it adds up to the mean gain.
    zone_gains_s: tuple[float, ...]
    #: Recovered time around each corner, from the end of the previous one to the start of the next
    #: one. These windows overlap: they must not be added up.
    corner_gains: tuple[Distribution | None, ...]
    #: Valid laps before and after.
    valid_laps: int
    neutral_valid_laps: int
    #: Whether both sessions turned the random draws into the same events.
    same_draws: bool
    #: Standard deviation of the lap times before and after: an effect on the regularity.
    std_s: float | None
    neutral_std_s: float | None

    @property
    def significant(self) -> bool:
        """Whether the interval of the mean gain leaves out zero."""
        interval = self.gain.mean_interval if self.gain else None
        return interval is not None and interval.excludes_zero()


@dataclass(frozen=True, slots=True)
class Interaction:
    """What two imperfections cost together beyond the sum of their own effects."""

    first: str
    second: str
    #: Gain of neutralising both, minus the gains of neutralising each.
    effect: Distribution | None


@dataclass(frozen=True, eq=False)
class CounterfactualAnalysis:
    """Effects of all the imperfections of one driver in one session."""

    session_id: str
    driver_id: str
    seed: int
    laps: int
    effects: tuple[CounterfactualEffect, ...]
    #: Time per lap recovered by neutralising everything.
    total: Distribution | None
    #: Laps valid in every session, on which the residual is computed.
    common_laps: int
    #: Mean total minus the sum of the mean gains, on the common laps. ``None`` without any.
    residual_s: float | None
    interactions: tuple[Interaction, ...]
    zone_names: tuple[str, ...]
    #: Number of sessions driven.
    runs: int
    warnings: tuple[str, ...]

    def effect(self, dimension: str) -> CounterfactualEffect:
        return next(item for item in self.effects if item.dimension == dimension)

    def ranked(self) -> tuple[CounterfactualEffect, ...]:
        """Imperfections of the driver, the most expensive first."""
        present = [item for item in self.effects if item.present and item.gain is not None]
        return tuple(sorted(present, key=lambda item: -item.gain.mean if item.gain else 0.0))

    def summary(self) -> dict[str, Any]:
        """Content of ``counterfactual.json``."""
        return {
            "format": "chrono-counterfactual",
            "version": ANALYSIS_FORMAT_VERSION,
            "chrono_version": __version__,
            "session_id": self.session_id,
            "driver": self.driver_id,
            "seed": self.seed,
            "laps": self.laps,
            "sessions_driven": self.runs,
            "effects": [
                dataclasses.asdict(item) | {"significant": item.significant}
                for item in self.effects
            ],
            "total": self.total.to_dict() if self.total else None,
            "common_laps": self.common_laps,
            "residual_s": self.residual_s,
            "interactions": [dataclasses.asdict(item) for item in self.interactions],
            "zones": list(self.zone_names),
            "warnings": list(self.warnings),
        }

    def export(self, directory: str | Path) -> Path:
        """Write ``counterfactual.json`` and ``counterfactual_zones.csv``."""
        directory = Path(directory)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            file = directory / "counterfactual.json"
            file.write_text(text + "\n", encoding="utf-8", newline="\n")
            with (directory / "counterfactual_zones.csv").open(
                "w", encoding="utf-8", newline=""
            ) as table:
                writer = csv.writer(table, lineterminator="\n")
                writer.writerow(["dimension", *self.zone_names])
                for item in self.effects:
                    if item.zone_gains_s:
                        gains = [f"{value:.6f}" for value in item.zone_gains_s]
                        writer.writerow([item.dimension, *gains])
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


@dataclass(frozen=True, slots=True)
class _Job:
    """Everything that defines a session."""

    vehicle: Vehicle
    path: LapPath
    driver: Driver
    laps: int
    seed: int
    sectors: int | None
    environment: Environment
    settings: SimulationSettings
    time_step_s: float


@dataclass(frozen=True, slots=True)
class _Run:
    """What is kept of a session: times by lap, ``nan`` for the laps that do not count."""

    times: FloatArray
    zones: FloatArray
    draws: tuple[int, int]

    @property
    def valid(self) -> int:
        return int(np.isfinite(self.times).sum())

    @property
    def std(self) -> float | None:
        kept = self.times[np.isfinite(self.times)]
        return float(kept.std(ddof=1)) if len(kept) > 1 else None


def explain_session(
    session: SessionResult | SessionData,
    *,
    interactions: bool = False,
    level: float = CONFIDENCE,
    workers: int = 1,
) -> CounterfactualAnalysis:
    """Measure what each imperfection of the driver costs in a session.

    With ``interactions``, all the pairs of imperfections are neutralised too: up to 21 more
    sessions. ``workers`` spreads the sessions over several processes, with the same results.
    """
    result = session.session if isinstance(session, SessionData) else session
    if result is None:
        raise ConfigurationError(
            "analyse contrefactuelle : une session exportée doit d'abord être rejouée, avec "
            "« restore_session »"
        )
    check_number("workers", workers, ge=1)
    driver = result.driver
    dimensions = (*DIMENSIONS, _DRIFT) if _DRIFT.affects(driver) else DIMENSIONS
    present = [item for item in dimensions if item.affects(driver)]
    everything = _without(driver, present)
    needed: dict[str, Driver] = {"none": everything}
    for item in present:
        needed[item.id] = _without(driver, [item])
        needed[f"alone:{item.id}"] = _without(driver, [d for d in present if d is not item])
    pairs = list(combinations(present, 2)) if interactions and len(present) > 1 else []
    for a, b in pairs:
        needed[f"{a.id}+{b.id}"] = _without(driver, [a, b])

    base = _summarize(result)
    runs, driven = _drive_all(result, needed, base, workers)
    perfect = runs["none"]
    effects = [
        _effect(item, item in present, base, runs, perfect, _windows(result.layout), level)
        for item in dimensions
    ]
    changed = [item.name for item in effects if not item.same_draws]
    warnings = [ADDITIVITY_WARNING] if len(present) > 1 else []
    if changed:
        warnings.append(
            f"tirages aléatoires différents après neutralisation ({', '.join(changed)}) : le "
            "nombre de zones de freinage change, l'effet mesuré comprend celui du hasard"
        )
    common = np.isfinite(base.times) & np.isfinite(perfect.times)
    for item in present:
        common &= np.isfinite(runs[item.id].times)
    total = base.times - perfect.times
    residual = None
    if common.any():
        gains = sum(float((base.times - runs[item.id].times)[common].mean()) for item in present)
        residual = float(total[common].mean()) - gains
    if base.valid < len(base.times):
        warnings.append(
            f"{len(base.times) - base.valid} tours non valides sur {len(base.times)} : ils ne "
            "comptent pas, le coût des erreurs est donc sous-estimé"
        )
    layout = result.layout
    return CounterfactualAnalysis(
        session_id=result.session_id,
        driver_id=driver.id,
        seed=result.seed,
        laps=len(result.laps),
        effects=tuple(effects),
        total=describe(total[np.isfinite(total)], level=level),
        common_laps=int(common.sum()),
        residual_s=residual,
        interactions=tuple(
            Interaction(a.id, b.id, _interaction(base, runs, a, b, level)) for a, b in pairs
        ),
        zone_names=tuple(zone.name for zone in layout.zones()) if layout else (),
        runs=driven,
        warnings=tuple(warnings),
    )


def restore_session(directory: str | Path, track: LapPath | None = None) -> SessionResult:
    """Drive an exported session again, and check that it is the same one.

    ``track`` is the track or the trajectory of the session; by default, the track delivered with
    CHRONO that has the same identifier. The identifier of the session proves that every input is
    the same: any difference is refused.
    """
    file = Path(directory) / "session.json"
    data = read_config(file)
    try:
        layout = read_layout(data)
        own = layout is not None and layout.sectors_origin == "track"
        settings = dict(data["settings"])
        time_step = settings.pop("time_step_s")
        del settings["sampling_s"]
        if track is None and "trajectory" in data:
            raise ConfigurationError(f"{file} : la trajectoire suivie doit être fournie")
        result = simulate_session(
            Vehicle.from_dict(data["vehicle"]),
            track or load_track(data["track"]["id"]),
            Driver.from_dict(data["driver"]),
            data["statistics"]["laps"],
            seed=data["seed"],
            sectors=None if own else len(data["statistics"]["sectors"]) or None,
            environment=Environment(**data["environment"]),
            settings=SimulationSettings(**settings),
            time_step_s=time_step,
        )
    except (KeyError, TypeError) as error:
        raise ConfigurationError(f"{file} : session illisible ({error!r})") from error
    if result.session_id != data["session_id"]:
        raise ConfigurationError(
            f"{file} : la session rejouée ({result.session_id}) n'est pas celle du fichier "
            f"({data['session_id']}) : circuit, trajectoire ou modèle différents"
        )
    return result


def paired_gain(
    session: SessionResult, vehicle: Vehicle, *, level: float = CONFIDENCE
) -> Distribution | None:
    """Time per lap that the same driver recovers with another car, or another setup.

    Same line, same draws. Only the laps valid with both cars count, ``None`` without any.
    """
    reference = session.reference
    layout = session.layout
    own = layout is not None and layout.sectors_origin == "track"
    other = _run(
        _Job(
            vehicle,
            reference.track,
            session.driver,
            len(session.laps),
            session.seed,
            None if own else len(session.sector_ends_m),
            reference.environment,
            reference.settings,
            session.time_step_s,
        )
    )
    gain = _summarize(session).times - other.times
    return describe(gain[np.isfinite(gain)], level=level)


def _without(driver: Driver, dimensions: Sequence[Dimension]) -> Driver:
    values = {name: value for item in dimensions for name, value in item.perfect}
    return driver.with_overrides(**values)


def _drive_all(
    result: SessionResult, needed: dict[str, Driver], base: _Run, workers: int
) -> tuple[dict[str, _Run], int]:
    """Drive the sessions needed, each distinct driver once."""
    layout = result.layout
    own = layout is not None and layout.sectors_origin == "track"
    jobs = {
        driver: _Job(
            result.reference.vehicle,
            result.reference.track,
            driver,
            len(result.laps),
            result.seed,
            None if own else len(result.sector_ends_m),
            result.reference.environment,
            result.reference.settings,
            result.time_step_s,
        )
        for driver in dict.fromkeys(needed.values())
        if driver != result.driver
    }
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
            found = dict(zip(jobs, pool.map(_run, jobs.values()), strict=True))
    else:
        found = {driver: _run(job) for driver, job in jobs.items()}
    found[result.driver] = base
    return {name: found[driver] for name, driver in needed.items()}, len(jobs)


def _run(job: _Job) -> _Run:
    """Top-level function: it runs in another process."""
    return _summarize(
        simulate_session(
            job.vehicle,
            job.path,
            job.driver,
            job.laps,
            seed=job.seed,
            sectors=job.sectors,
            environment=job.environment,
            settings=job.settings,
            time_step_s=job.time_step_s,
        )
    )


def _summarize(result: SessionResult) -> _Run:
    zones = len(result.layout.zones()) if result.layout else 0
    empty = (np.nan,) * zones
    return _Run(
        times=np.array(
            [lap.lap_time_s if lap.valid else np.nan for lap in result.laps], dtype=np.float64
        ),
        zones=np.array([lap.zone_times_s if lap.valid else empty for lap in result.laps]),
        draws=result.plan.draws,
    )


def _effect(
    item: Dimension,
    present: bool,
    base: _Run,
    runs: dict[str, _Run],
    perfect: _Run,
    windows: list[list[int]],
    level: float,
) -> CounterfactualEffect:
    neutral = runs[item.id] if present else base
    alone = runs[f"alone:{item.id}"] if present else perfect
    gain, cost = base.times - neutral.times, alone.times - perfect.times
    kept = np.isfinite(gain)
    zones = (base.zones - neutral.zones)[kept] if base.zones.size else np.zeros((0, 0))
    return CounterfactualEffect(
        dimension=item.id,
        name=item.name,
        present=present,
        gain=describe(gain[kept], level=level),
        alone=describe(cost[np.isfinite(cost)], level=level),
        zone_gains_s=tuple(zones.mean(axis=0).tolist()) if len(zones) else (),
        corner_gains=tuple(
            describe(zones[:, window].sum(axis=1), level=level) if len(zones) else None
            for window in windows
        ),
        valid_laps=base.valid,
        neutral_valid_laps=neutral.valid,
        same_draws=base.draws == neutral.draws,
        std_s=base.std,
        neutral_std_s=neutral.std,
    )


def _windows(layout: TrackLayout | None) -> list[list[int]]:
    """For each corner, ranks of its zone and of the straights on each side."""
    if layout is None or not layout.corners:
        return []
    zones = layout.zones()
    last = layout.corners[-1].number
    windows = []
    for corner in layout.corners:
        before = corner.number - 1 or last
        windows.append(
            [
                index
                for index, zone in enumerate(zones)
                if zone.corner == corner.number
                or (zone.kind == "straight" and zone.corner == before)
            ]
        )
    return windows


def _interaction(
    base: _Run, runs: dict[str, _Run], a: Dimension, b: Dimension, level: float
) -> Distribution | None:
    both, first, second = runs[f"{a.id}+{b.id}"], runs[a.id], runs[b.id]
    # (T - T_ab) - (T - T_a) - (T - T_b)
    effect = first.times + second.times - both.times - base.times
    return describe(effect[np.isfinite(effect)], level=level)
