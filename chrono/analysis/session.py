"""What a session says of its driver: pace, regularity, sectors, corners and theoretical best."""

from __future__ import annotations

import csv
import dataclasses
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
from scipy.special import ndtri

from chrono._version import ANALYSIS_FORMAT_VERSION, __version__
from chrono.analysis.influence import Influences
from chrono.analysis.laps import rank_of
from chrono.analysis.statistics import (
    CONFIDENCE,
    MINIMUM_SAMPLE,
    Distribution,
    Interval,
    describe,
    difference_interval,
)
from chrono.core.config import read_config
from chrono.core.errors import ConfigurationError, ExportError
from chrono.drivers.car import Event, EventKind
from chrono.drivers.session import DrivenLap, SessionResult
from chrono.telemetry.comparison import check_comparable
from chrono.telemetry.trace import (
    LapContext,
    LapTrace,
    check_version,
    engine_context,
    lap_trace,
    read_layout,
    read_trace,
    vehicle_key,
)
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import TrackLayout

REFERENCES = ("engine", "best", "median")
_PART_COLUMNS = (
    "part",
    "kind",
    "end_m",
    "reference_s",
    "best_s",
    "best_lap",
    "mean_s",
    "median_s",
    "std_s",
    "worst_s",
    "mean_low_s",
    "mean_high_s",
    "mean_gap_s",
)
#: Assumptions of the sum of the best sectors, given with every result.
THEORETICAL_BEST_LIMITS = (
    "somme de temps réalisés dans des tours différents : aucun tour ne l'a atteinte",
    "deux meilleurs secteurs peuvent être incompatibles : la vitesse de sortie de l'un n'est pas "
    "forcément la vitesse d'entrée de l'autre, ni la trajectoire",
    "minimum d'un échantillon : il baisse quand le nombre de tours ou de parties augmente",
)
#: Given with every interval on the laps of a driver whose pace drifts, see ``docs/STATISTICS.md``.
DRIFT_WARNING = (
    "le rythme du pilote dérive d'un tour à l'autre : les tours se ressemblent et les intervalles "
    "sont trop étroits, surtout sur une session courte"
)


@dataclass(frozen=True, eq=False)
class SessionData:
    """What the analyses need from a session, computed here or read from its export."""

    label: str
    context: LapContext
    laps: tuple[DrivenLap, ...]
    sector_ends_m: tuple[float, ...]
    engine_lap_time_s: float
    #: Lap of the engine, ``None`` if the export does not hold it.
    engine: LapTrace | None
    #: Whether each lap is drawn independently of the others.
    independent: bool
    driver: dict[str, Any]
    seed: int | None = None
    #: ``None`` for an exported session: its laps cannot be driven again.
    session: SessionResult | None = None
    directory: Path | None = None
    #: What the other cars did, for the laps of a race.
    influences: Influences | None = None
    _traces: dict[int, LapTrace] = field(default_factory=dict, repr=False)

    @property
    def layout(self) -> TrackLayout | None:
        return self.context.layout

    @property
    def drifts(self) -> bool:
        """Whether the pace of the driver drifts slowly: close laps look like one another."""
        return bool(self.driver.get("pace_variation"))

    @cached_property
    def valid_laps(self) -> tuple[DrivenLap, ...]:
        return tuple(lap for lap in self.laps if lap.valid)

    @property
    def lap_times_s(self) -> FloatArray:
        return np.array([lap.lap_time_s for lap in self.valid_laps], dtype=np.float64)

    def lap(self, number: int) -> DrivenLap:
        for lap in self.laps:
            if lap.number == number:
                return lap
        raise ConfigurationError(f"{self.label} : tour {number} absent de la session")

    def has_trace(self, number: int) -> bool:
        """Whether the telemetry of a lap is available."""
        if not self.lap(number).completed:
            return False
        if self.session is not None or number in self._traces:
            return True
        return self.directory is not None and _lap_file(self.directory, number).is_file()

    def trace(self, number: int) -> LapTrace:
        """Telemetry of one completed lap, kept once computed or read."""
        if number not in self._traces:
            if not self.has_trace(number):
                raise ConfigurationError(f"{self.label} : télémétrie du tour {number} absente")
            if self.session is not None:
                trace = self.session.trace(number)
            else:
                trace = read_trace(_lap_file(self.directory or Path(), number))
            self._traces[number] = trace
        return self._traces[number]


def session_data(session: SessionData | SessionResult | str | Path) -> SessionData:
    """Common view of a computed session or of the directory of an exported one."""
    if isinstance(session, SessionData):
        return session
    if isinstance(session, SessionResult):
        reference = engine_context(session.reference)
        return SessionData(
            label=f"{session.driver.name}, {session.reference.vehicle.name}",
            context=dataclasses.replace(
                reference,
                driver_id=session.driver.id,
                kind="driver",
                run_id=session.session_id,
                driver_model_version=session.driver.model_version,
                layout=session.layout,
                valid=None,
            ),
            laps=session.laps,
            sector_ends_m=session.sector_ends_m,
            engine_lap_time_s=session.reference.lap_time_s,
            engine=lap_trace(session.reference, "moteur"),
            independent=not session.driver.pace_variation,
            driver=session.driver.to_dict(),
            seed=session.seed,
            session=session,
        )
    return _read_session(Path(session))


@dataclass(frozen=True, slots=True)
class PartStatistics:
    """Times of the valid laps in one sector, corner or straight."""

    name: str
    kind: str
    end_m: float
    #: Time of the reference there, ``None`` if it is not known.
    reference_s: float | None
    times: Distribution
    #: Lap with the best time, and number of valid laps.
    best_lap: int

    @property
    def mean_gap_s(self) -> float | None:
        return None if self.reference_s is None else self.times.mean - self.reference_s

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self) | {"mean_gap_s": self.mean_gap_s}


@dataclass(frozen=True, slots=True)
class TheoreticalBest:
    """Sum of the best times of each part. A description of the laps, not a lap to expect."""

    time_s: float
    #: Lap that gave the best time of each part.
    laps: tuple[int, ...]
    #: Gain over the best real lap.
    gain_s: float
    partition: str
    limits: tuple[str, ...] = THEORETICAL_BEST_LIMITS

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass(frozen=True, eq=False)
class SessionAnalysis:
    """Statistics of one session, compared with a reference."""

    data: SessionData
    #: ``engine``, ``best``, ``median`` or ``lap``.
    reference_choice: str
    #: Lap taken as the reference, ``None`` for the engine.
    reference_lap: int | None
    reference_s: float
    #: Times of the valid laps, ``None`` without any.
    lap_times: Distribution | None
    #: Share of the laps that count, with its interval (Wilson).
    invalid_rate: float
    invalid_rate_interval: Interval
    sector_statistics: tuple[PartStatistics, ...]
    zone_statistics: tuple[PartStatistics, ...]
    theoretical_best: TheoreticalBest | None
    #: Same with the corners and the straights: more parts, hence a lower and less realistic time.
    theoretical_best_by_zone: TheoreticalBest | None
    level: float
    block: int
    warnings: tuple[str, ...]

    @property
    def best_lap(self) -> DrivenLap | None:
        laps = self.data.valid_laps
        return laps[rank_of(self.data.lap_times_s.tolist(), "best")] if laps else None

    @property
    def gaps_s(self) -> FloatArray:
        """Gap of each valid lap to the reference."""
        return self.data.lap_times_s - self.reference_s

    @property
    def variation(self) -> float | None:
        """Standard deviation divided by the mean: the lack of regularity, whatever the track."""
        times = self.lap_times
        return None if times is None or times.std is None else times.std / times.mean

    def summary(self) -> dict[str, Any]:
        """Content of ``analysis.json``."""
        data, best = self.data, self.best_lap
        return {
            "format": "chrono-analysis",
            "version": ANALYSIS_FORMAT_VERSION,
            "chrono_version": __version__,
            "session": {"label": data.label} | data.context.identity() | {"seed": data.seed},
            "driver": data.driver,
            "parameters": {"confidence": self.level, "block": self.block},
            "reference": {
                "choice": self.reference_choice,
                "lap": self.reference_lap,
                "lap_time_s": self.reference_s,
            },
            "engine_lap_time_s": data.engine_lap_time_s,
            "laps": len(data.laps),
            "completed_laps": sum(lap.completed for lap in data.laps),
            "valid_laps": len(data.valid_laps),
            "invalid_rate": self.invalid_rate,
            "invalid_rate_interval": dataclasses.asdict(self.invalid_rate_interval),
            "best_lap": best.number if best else None,
            "lap_times": self.lap_times.to_dict() if self.lap_times else None,
            "coefficient_of_variation": self.variation,
            "sectors": [item.to_dict() for item in self.sector_statistics],
            "zones": [item.to_dict() for item in self.zone_statistics],
            "theoretical_best": self.theoretical_best.to_dict() if self.theoretical_best else None,
            "theoretical_best_by_zone": self.theoretical_best_by_zone.to_dict()
            if self.theoretical_best_by_zone
            else None,
            "layout": data.layout.to_dict() if data.layout else None,
            "warnings": list(self.warnings),
        }

    def export(self, directory: str | Path) -> Path:
        """Write ``analysis.json`` and ``parts.csv``: one row for each sector and each zone."""
        directory = Path(directory)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            (directory / "analysis.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            with (directory / "parts.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(_PART_COLUMNS)
                for part in (*self.sector_statistics, *self.zone_statistics):
                    times, interval = part.times, part.times.mean_interval
                    values = [
                        part.reference_s,
                        times.minimum,
                        part.best_lap,
                        times.mean,
                        times.median,
                        times.std,
                        times.maximum,
                        interval.low if interval else None,
                        interval.high if interval else None,
                        part.mean_gap_s,
                    ]
                    writer.writerow(
                        [part.name, part.kind, f"{part.end_m:.3f}"]
                        + [
                            "" if v is None else v if isinstance(v, int) else f"{v:.6f}"
                            for v in values
                        ]
                    )
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def analyze_session(
    session: SessionData | SessionResult | str | Path,
    reference: str | int = "best",
    *,
    level: float = CONFIDENCE,
    block: int | None = None,
) -> SessionAnalysis:
    """Describe a session and compare its laps with a reference.

    ``reference`` is ``"engine"``, ``"best"``, ``"median"`` or the number of a lap. Only the valid
    laps enter the statistics. ``block`` groups consecutive laps for the intervals; by default, the
    laps count as independent if the session draws them so, and are paired otherwise. If the pace of
    the driver drifts, the groups are as long as the smallest sample allows.
    """
    data = session_data(session)
    valid = data.valid_laps
    if block is None:
        longest = len(valid) // MINIMUM_SAMPLE if data.drifts else 0
        block = 1 if data.independent else max(2, longest)
    warnings = []
    choice, chosen = _reference(data, reference)
    if choice != "engine" and chosen is None:
        # Nothing to compare with, but the session can still be described.
        warnings.append("aucun tour valide : le tour du moteur sert de référence")
        choice = "engine"
    times = describe(data.lap_times_s, level=level, block=block)
    if times is None:
        warnings.append("aucun tour valide : aucune statistique possible")
    elif times.mean_interval is None:
        warnings.append(
            f"{len(valid)} tours valides : trop peu pour un intervalle de confiance de la moyenne"
        )
    elif not data.independent and times.autocorrelation is None:
        warnings.append("trop peu de tours pour mesurer leur dépendance")
    if data.drifts:
        warnings.append(DRIFT_WARNING)
    if data.layout is None:
        warnings.append("virages inconnus : seuls les secteurs sont analysés")

    sectors = [[*lap.sector_times_s] for lap in valid]
    zones = [[*lap.zone_times_s] for lap in valid if lap.zone_times_s]
    names = [(f"S{i}", "sector", end) for i, end in enumerate(_sector_ends(data), start=1)]
    zone_names: list[tuple[str, str, float]] = [
        (zone.name, zone.kind, zone.intervals[-1][1])
        for zone in (data.layout.zones() if data.layout and zones else ())
    ]
    expected = _reference_parts(data, chosen)
    numbers = [lap.number for lap in valid]
    parts = [
        _part_statistics(rows, labels, known, numbers, level, block)
        for rows, labels, known in (
            (sectors, names, expected[0]),
            (zones, zone_names, expected[1]),
        )
    ]
    return SessionAnalysis(
        data=data,
        reference_choice=choice,
        reference_lap=chosen.number if chosen else None,
        reference_s=chosen.lap_time_s
        if chosen and chosen.lap_time_s is not None
        else data.engine_lap_time_s,
        lap_times=times,
        invalid_rate=1.0 - len(valid) / len(data.laps),
        invalid_rate_interval=_wilson(len(data.laps) - len(valid), len(data.laps), level),
        sector_statistics=parts[0],
        zone_statistics=parts[1],
        theoretical_best=_theoretical_best(parts[0], times, "secteurs"),
        theoretical_best_by_zone=_theoretical_best(parts[1], times, "virages et lignes droites"),
        level=level,
        block=block,
        warnings=tuple(warnings),
    )


@dataclass(frozen=True, slots=True)
class PartGap:
    """Mean time of one session minus the one of another, in one part of the lap."""

    name: str
    kind: str
    reference_s: float
    other_s: float
    #: ``None`` if there are too few laps.
    interval: Interval | None

    @property
    def gap_s(self) -> float:
        return self.other_s - self.reference_s

    @property
    def reliable(self) -> bool:
        """Whether the sign of the gap is known at the level of the interval."""
        return self.interval is not None and self.interval.excludes_zero()

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self) | {"gap_s": self.gap_s, "reliable": self.reliable}


@dataclass(frozen=True, eq=False)
class SessionGap:
    """Difference of pace between two sessions on the same track."""

    reference: SessionData
    other: SessionData
    total: PartGap
    sectors: tuple[PartGap, ...]
    zones: tuple[PartGap, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference.label,
            "other": self.other.label,
            "total": self.total.to_dict(),
            "sectors": [part.to_dict() for part in self.sectors],
            "zones": [part.to_dict() for part in self.zones],
            "warnings": list(self.warnings),
        }


def compare_sessions(
    reference: SessionData | SessionResult | str | Path,
    other: SessionData | SessionResult | str | Path,
    *,
    level: float = CONFIDENCE,
) -> SessionGap:
    """Compare the valid laps of two sessions, as two separate series."""
    first, second = session_data(reference), session_data(other)
    warnings = _check_sessions(first, second)
    laps = (first.valid_laps, second.valid_laps)
    for data, valid in zip((first, second), laps, strict=True):
        if not valid:
            raise ConfigurationError(f"{data.label} : aucun tour valide à comparer")

    def gap(name: str, kind: str, a: Sequence[float], b: Sequence[float]) -> PartGap:
        interval = difference_interval(a, b, level=level)
        return PartGap(name, kind, float(np.mean(a)), float(np.mean(b)), interval)

    def columns(attribute: str) -> list[tuple[list[float], list[float]]]:
        rows = [[getattr(lap, attribute) for lap in valid] for valid in laps]
        if not all(all(row) for row in rows) or len(rows[0][0]) != len(rows[1][0]):
            return []
        transposed = [list(zip(*row, strict=True)) for row in rows]
        return [(list(a), list(b)) for a, b in zip(*transposed, strict=True)]

    zones = first.layout.zones() if first.layout else ()
    zone_columns = columns("zone_times_s") if zones else []
    return SessionGap(
        reference=first,
        other=second,
        total=gap("tour", "lap", first.lap_times_s.tolist(), second.lap_times_s.tolist()),
        sectors=tuple(
            gap(f"S{i}", "sector", a, b)
            for i, (a, b) in enumerate(columns("sector_times_s"), start=1)
        ),
        zones=tuple(
            gap(zone.name, zone.kind, a, b)
            for zone, (a, b) in zip(zones, zone_columns, strict=False)
        ),
        warnings=warnings,
    )


def _check_sessions(first: SessionData, second: SessionData) -> tuple[str, ...]:
    """Same rules as for two laps, whether their telemetry is known or not."""
    lengths = [
        data.layout.length_m if data.layout else data.sector_ends_m[-1] for data in (first, second)
    ]

    def stand_in(data: SessionData, length: float) -> LapTrace:
        ends = np.array([0.0, length])
        return LapTrace(data.label, ends, ends, np.ones(2), None, context=data.context)

    traces = [stand_in(data, length) for data, length in zip((first, second), lengths, strict=True)]
    warnings = list(check_comparable(*traces))
    if first.drifts or second.drifts:
        warnings.append(DRIFT_WARNING)
    if first.context.vehicle_key != second.context.vehicle_key:
        warnings.append(
            f"voitures différentes : {first.context.vehicle_id} et {second.context.vehicle_id}, "
            "l'écart ne vient pas seulement des pilotes"
        )
    if [round(end, 3) for end in first.sector_ends_m] != [
        round(end, 3) for end in second.sector_ends_m
    ]:
        warnings.append("secteurs ou trajectoires différents : écarts par secteur à interpréter")
    return tuple(warnings)


def _reference(data: SessionData, reference: str | int) -> tuple[str, DrivenLap | None]:
    if isinstance(reference, int) and not isinstance(reference, bool):
        lap = data.lap(reference)
        if not lap.completed:
            raise ConfigurationError(f"tour {reference} abandonné : il ne peut servir de référence")
        return "lap", lap
    if reference not in REFERENCES:
        raise ConfigurationError(
            f"référence « {reference} » inconnue : {', '.join(REFERENCES)} ou un numéro de tour"
        )
    if reference == "engine" or not data.valid_laps:
        return str(reference), None
    return str(reference), data.valid_laps[rank_of(data.lap_times_s.tolist(), str(reference))]


def _reference_parts(
    data: SessionData, lap: DrivenLap | None
) -> tuple[Sequence[float] | None, Sequence[float] | None]:
    """Times of the reference in the sectors and in the zones."""
    if lap is not None:
        return lap.sector_times_s, lap.zone_times_s or None
    if data.engine is None or data.layout is None:
        return None, None
    engine = data.engine.scaled(data.layout.length_m)
    ends = np.array([0.0, *data.layout.sector_ends_m])
    return (
        np.diff(engine.time_at(ends)).tolist(),
        [engine.duration(zone.intervals) for zone in data.layout.zones()],
    )


def _sector_ends(data: SessionData) -> tuple[float, ...]:
    return data.layout.sector_ends_m if data.layout else data.sector_ends_m


def _part_statistics(
    rows: list[list[float]],
    labels: list[tuple[str, str, float]],
    known: Sequence[float] | None,
    numbers: list[int],
    level: float,
    block: int,
) -> tuple[PartStatistics, ...]:
    result = []
    for index, (name, kind, end) in enumerate(labels if rows else []):
        column = np.array([row[index] for row in rows])
        times = describe(column, level=level, block=block)
        if times is not None:
            result.append(
                PartStatistics(
                    name=name,
                    kind=kind,
                    end_m=end,
                    reference_s=None if known is None else float(known[index]),
                    times=times,
                    best_lap=numbers[int(column.argmin())],
                )
            )
    return tuple(result)


def _theoretical_best(
    parts: tuple[PartStatistics, ...], times: Distribution | None, partition: str
) -> TheoreticalBest | None:
    if not parts or times is None:
        return None
    total = math.fsum(part.times.minimum for part in parts)
    return TheoreticalBest(
        time_s=total,
        laps=tuple(part.best_lap for part in parts),
        gain_s=times.minimum - total,
        partition=partition,
    )


def _wilson(count: int, total: int, level: float) -> Interval:
    """Interval of a proportion, valid for few laps and for rates close to 0."""
    z = float(ndtri(0.5 + 0.5 * level))
    share = count / total
    scale = 1.0 + z * z / total
    middle = (share + z * z / (2.0 * total)) / scale
    half = z / scale * math.sqrt(share * (1.0 - share) / total + z * z / (4.0 * total * total))
    return Interval(max(0.0, middle - half), min(1.0, middle + half), level, "Wilson")


# Exported sessions ----------------------------------------------------------------------------


def _lap_file(directory: Path, number: int) -> Path:
    return directory / f"lap_{number:03d}.csv"


def _read_session(directory: Path) -> SessionData:
    """Read the directory written by :meth:`SessionResult.export`, of any version."""
    file = directory / "session.json"
    data = read_config(file)
    if data.get("format") != "chrono-session":
        raise ConfigurationError(f"{file} : ce n'est pas une session de CHRONO")
    check_version(file, data.get("version"))
    layout = read_layout(data)
    try:
        events: dict[int, list[Event]] = {}
        for row in _rows(directory / "events.csv"):
            event = Event(
                EventKind(row["kind"]),
                int(row["corner"]),
                float(row["distance_m"]),
                float(row["value"]),
            )
            events.setdefault(int(row["lap"]), []).append(event)
        zones = {
            int(row.pop("lap")): tuple(float(value) for value in row.values())
            for row in _rows(directory / "zones.csv", missing=layout is None)
        }
        laps = tuple(
            DrivenLap(
                number=int(row["lap"]),
                lap_time_s=float(row["lap_time_s"]) if row["lap_time_s"] else None,
                sector_times_s=tuple(
                    float(value)
                    for name, value in row.items()
                    if name.startswith("sector_") and value
                ),
                events=tuple(events.get(int(row["lap"]), ())),
                max_speed_mps=float(row["max_speed_mps"]),
                rms_deviation_m=float(row["rms_deviation_m"]),
                zone_times_s=zones.get(int(row["lap"]), ()),
            )
            for row in _rows(directory / "laps.csv")
        )
        statistics = data["statistics"]
        if len(laps) != statistics["laps"]:
            raise ConfigurationError(
                f"{directory} : {len(laps)} tours dans laps.csv, {statistics['laps']} annoncés"
            )
        ends = tuple(float(item["end_m"]) for item in statistics["sectors"])
        engine_time = float(statistics["reference_lap_time_s"])
        engine_file = directory / "engine" / "telemetry.csv"
        engine = read_trace(engine_file) if engine_file.is_file() else None
        return SessionData(
            label=f"{data['driver']['name']}, {data['vehicle']['name']}",
            context=LapContext(
                track_id=data["track"]["id"],
                vehicle_id=data["vehicle"]["id"],
                vehicle_key=vehicle_key(data["vehicle"]),
                driver_id=data["driver"]["id"],
                kind="driver",
                run_id=data["session_id"],
                physics_model_version=data["physics_model_version"],
                driver_model_version=data["driver_model_version"],
                environment=data["environment"],
                layout=layout,
            ),
            laps=laps,
            sector_ends_m=ends or (float(data["track"]["length_m"]),),
            engine_lap_time_s=engine_time,
            engine=dataclasses.replace(engine, label="moteur") if engine else None,
            independent=not data["driver"].get("pace_variation"),
            driver=data["driver"],
            seed=data["seed"],
            directory=directory,
        )
    except ConfigurationError:
        raise
    except (KeyError, TypeError, ValueError) as error:
        raise ConfigurationError(f"{directory} : session illisible ({error!r})") from error


def _rows(path: Path, missing: bool = False) -> list[dict[str, str]]:
    if missing and not path.is_file():
        return []
    try:
        with path.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise ConfigurationError(f"{path} : lecture impossible ({error})") from error
