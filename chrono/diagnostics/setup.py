"""Findings on the setup of the car, only from lap times really computed.

The lap time of the engine is computed around the present setup. A parameter is only mentioned if a
change of a tenth of its range gains more than the threshold, on two meshes. The gain is the one of
a perfect driver on an unchanged line. If a session is given, its driver tries the new setup too,
with the same draws, and the finding tells whether he gains from it.
"""

from __future__ import annotations

import dataclasses

from chrono.analysis.counterfactual import paired_gain
from chrono.analysis.statistics import CONFIDENCE
from chrono.diagnostics.findings import (
    Confirmation,
    Evidence,
    Experiment,
    Finding,
    Observation,
    Reliability,
)
from chrono.diagnostics.rules import FindingKind
from chrono.diagnostics.thresholds import DiagnosticThresholds
from chrono.diagnostics.wording import number
from chrono.drivers.session import SessionResult
from chrono.optimization.setup import SensitivityPoint, setup_sensitivity
from chrono.physics.environment import Environment
from chrono.simulation.lap import simulate_lap
from chrono.simulation.settings import SimulationSettings
from chrono.tracks.model import LapPath, track_of
from chrono.vehicles.model import Vehicle

NAMES = {
    "downforce_coefficient": "coefficient d'appui",
    "final_drive_ratio": "rapport de pont",
    "front_brake_fraction": "répartition de freinage avant",
}
METHOD = (
    "temps au tour du moteur recalculé de part et d'autre du réglage actuel, un paramètre à la "
    "fois, trajectoire inchangée ; écart confirmé avec un maillage deux fois plus fin"
)


def diagnose_setup(
    vehicle: Vehicle,
    path: LapPath,
    *,
    session: SessionResult | None = None,
    thresholds: DiagnosticThresholds | None = None,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
    share: float = 0.1,
    level: float = CONFIDENCE,
) -> tuple[Finding, ...]:
    """Setup changes that the engine finds faster, the most effective first.

    ``session`` must have been driven with this car on this path. It is driven again with each
    proposed setup.
    """
    thresholds = thresholds or DiagnosticThresholds()
    environment, settings = environment or Environment(), settings or SimulationSettings()
    points = setup_sensitivity(
        vehicle, path, share=share, environment=environment, settings=settings
    )
    fine = dataclasses.replace(settings, step_m=0.5 * settings.step_m)
    findings = []
    for name in dict.fromkeys(point.parameter for point in points):
        now, *tried = [point for point in points if point.parameter == name]
        if not tried:
            continue
        best = min(tried, key=lambda point: point.lap_time_s)
        if now.lap_time_s - best.lap_time_s < thresholds.time_loss_s:
            continue
        tuned = vehicle.with_setup(**{name: best.value})
        confirmed = [
            simulate_lap(car, path, environment=environment, settings=fine).lap_time_s
            for car in (vehicle, tuned)
        ]
        gain = confirmed[0] - confirmed[1]
        if gain < thresholds.time_loss_s:
            continue
        findings.append(_finding(vehicle, tuned, path, name, now, best, gain, session, level))
    return tuple(sorted(findings, key=lambda item: -item.loss_per_lap_s))


def _finding(
    vehicle: Vehicle,
    tuned: Vehicle,
    path: LapPath,
    name: str,
    now: SensitivityPoint,
    best: SensitivityPoint,
    gain: float,
    session: SessionResult | None,
    level: float,
) -> Finding:
    label = NAMES[name]
    track = track_of(path)
    length = track.length_m if track else path.length_m
    confirmation = None
    if session is not None:
        driven = paired_gain(session, tuned, level=level)
        if driven is not None:
            interval = driven.mean_interval
            confirmation = Confirmation(
                dimension=name,
                name=label,
                gain_s=driven.mean,
                interval=interval,
                confirmed=interval is not None and interval.low > 1e-9,
            )
    change = best.value - now.value
    article = "la" if name == "front_brake_fraction" else "le"
    return Finding(
        id=f"{vehicle.id}/setup/{name}",
        kind=FindingKind.SETUP,
        title=f"Réglage perfectible : {label}",
        statement=(
            f"Réglage : le moteur gagne {number(gain, 's')} par tour quand {article} {label} passe "
            f"de {number(now.value, '')} à {number(best.value, '')}, pour un pilote parfait."
        ),
        evidence=Evidence.HYPOTHESIS,
        reliability=Reliability.COMPUTED,
        confirmation=confirmation,
        track_id=track.id if track else path.id,
        vehicle_id=vehicle.id,
        driver_id=session.driver.id if session else None,
        run_id=session.session_id if session else None,
        laps=(),
        laps_analysed=1,
        sector=None,
        corner=None,
        corner_name="",
        start_m=0.0,
        end_m=length,
        phases=("lap",),
        loss_s=gain,
        loss_per_lap_s=gain,
        interval=None,
        observations=(
            Observation(name, label, "", now.value, best.value, change),
            Observation(
                "engine_lap_time",
                "temps au tour du moteur",
                "s",
                now.lap_time_s,
                best.lap_time_s,
                best.lap_time_s - now.lap_time_s,
            ),
        ),
        reference="le moteur avec le réglage actuel",
        method=METHOD,
        hypotheses=(
            "la trajectoire reste la même",
            "les autres réglages ne changent pas : leurs effets peuvent se combiner",
        ),
        limits=(
            "gain d'un pilote parfait : celui d'un pilote réel peut être nul ou négatif",
            "valable pour les équations du modèle, pas pour une voiture réelle",
        ),
        correctable=True,
        experiment=Experiment(
            text=(
                f"{'Augmenter' if change > 0 else 'Réduire'} {article} {label} de "
                f"{number(abs(change), '')} et comparer deux séries de tours."
            ),
            variable=label,
            change=change,
            unit="",
            measure="temps au tour, tours valides seulement",
            start_m=0.0,
            end_m=length,
            laps_needed=None,
        ),
    )
