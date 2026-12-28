"""The virtual engineer on the laps of a race: the others are not mistakes of the driver."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path

import jsonschema
import pytest

from chrono import RaceResult, RaceSimulation, diagnose_session, engineer_report
from chrono.analysis.influence import Influence
from chrono.core.errors import ConfigurationError
from chrono.diagnostics import FindingKind
from chrono.diagnostics.rules import INFLUENCED, LapFinding, attribute
from chrono.racing import LapKind, SpanKind
from chrono.racing.context import LapTraffic, RaceInfluences, lap_traffic
from chrono.racing.control import Span

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
FROM_OTHERS = set(INFLUENCED.values())

shared = pytest.mark.xdist_group("race")


def lap(*spans: tuple[SpanKind, float, float]) -> LapTraffic:
    """One lap of 1000 m in 50 s, with what the traffic did at 20 m/s."""
    known = [Span(kind, low / 20, high / 20, low, high) for kind, low, high in spans]
    (result,) = lap_traffic(known, [50.0], [], [], 1000.0)
    return result


@pytest.mark.parametrize(
    ("spans", "kind", "cause"),
    [
        ([], LapKind.FREE, None),
        # Outside the corner that is looked at.
        ([(SpanKind.HELD, 0.0, 180.0)], LapKind.HINDERED, None),
        ([(SpanKind.HELD, 150.0, 250.0)], LapKind.HINDERED, Influence.TRAFFIC),
        ([(SpanKind.DANGER, 220.0, 240.0)], LapKind.HINDERED, Influence.TRAFFIC),
        ([(SpanKind.ASIDE, 150.0, 290.0)], LapKind.HINDERED, Influence.MANOEUVRE),
        ([(SpanKind.BEHIND, 100.0, 400.0)], LapKind.INFLUENCED, Influence.UNCERTAIN),
        ([(SpanKind.SLIPSTREAM, 100.0, 400.0)], LapKind.INFLUENCED, Influence.UNCERTAIN),
        ([(SpanKind.BESIDE, 100.0, 400.0)], LapKind.INFLUENCED, Influence.UNCERTAIN),
        # The longest certain cause wins over the others.
        (
            [(SpanKind.HELD, 200.0, 220.0), (SpanKind.ASIDE, 220.0, 300.0)],
            LapKind.HINDERED,
            Influence.MANOEUVRE,
        ),
        (
            [(SpanKind.BEHIND, 100.0, 400.0), (SpanKind.HELD, 200.0, 230.0)],
            LapKind.HINDERED,
            Influence.TRAFFIC,
        ),
    ],
)
def test_why_a_corner_is_slow(
    spans: Sequence[tuple[SpanKind, float, float]], kind: LapKind, cause: Influence | None
) -> None:
    traffic = lap(*spans)
    assert traffic.kind is kind
    influences = RaceInfluences({4: traffic})
    assert influences.cause(4, [(200.0, 300.0)]) is cause
    assert influences.cause(5, [(200.0, 300.0)]) is None
    assert bool(influences.notes([4])) == (kind is not LapKind.FREE)
    assert influences.notes([5]) == ()


def test_a_record_over_the_line_is_shared_between_two_laps() -> None:
    span = Span(SpanKind.HELD, 45.0, 55.0, 900.0, 1100.0)
    first, second = lap_traffic([span], [50.0, 98.0], [], [], 1000.0)
    assert (first.held_s, second.held_s) == (5.0, 5.0)
    assert first.zones == ((SpanKind.HELD, 900.0, 1000.0),)
    assert second.zones == ((SpanKind.HELD, 0.0, 100.0),)
    assert (first.lap_time_s, second.lap_time_s) == (50.0, 48.0)


def test_the_loss_changes_hands_but_not_its_size() -> None:
    found = (
        LapFinding(3, FindingKind.EARLY_BRAKING, ("approach", "entry"), 0.12),
        LapFinding(3, FindingKind.POOR_EXIT, ("exit",), 0.05),
    )
    assert attribute(found, None) == found
    assert attribute((), Influence.TRAFFIC) == ()
    for influence, kind in INFLUENCED.items():
        (only,) = attribute(found, influence)
        assert (only.corner, only.kind) == (3, kind)
        assert only.phases == ("approach", "entry", "exit")
        assert only.loss_s == pytest.approx(0.17)


@shared
def test_a_held_driver_makes_no_mistake(race: RaceResult) -> None:
    """The fast car stuck behind the others, with and without what the race knows."""
    session = race.session("car03")
    (second, *_) = race.traffic("car03")[1:]
    assert second.held_s > 20.0
    blind = diagnose_session(dataclasses.replace(session, influences=None))
    assert not {finding.kind for finding in blind.findings} & FROM_OTHERS
    # Without the race, the lap spent behind a slower car looks like a shy driver.
    shy = [f for f in blind.findings if f.kind is FindingKind.UNUSED_GRIP and f.laps == (2,)]
    assert len(shy) > 3
    diagnosis = diagnose_session(session)
    held = [f for f in diagnosis.findings if f.kind is FindingKind.TRAFFIC]
    assert {f.corner for f in shy} <= {f.corner for f in held}
    for finding in diagnosis.findings:
        if finding.kind in FROM_OTHERS:
            assert not finding.correctable
            assert finding.experiment is None
        else:
            assert 2 not in finding.laps
    # The same time is lost: only the reason changes.
    assert diagnosis.gap_s == blind.gap_s
    assert any("tours gênés par le trafic : 2" in note for note in diagnosis.notes)


@shared
def test_the_mistakes_of_a_free_driver_stay(race: RaceResult) -> None:
    session = race.session("car01")
    assert race.traffic("car01")[1].kind is LapKind.FREE
    diagnosis = diagnose_session(session)
    blind = diagnose_session(dataclasses.replace(session, influences=None))
    late = [f for f in diagnosis.findings if f.kind is FindingKind.LATE_BRAKING]
    assert late
    assert [(f.corner, f.laps, f.loss_s) for f in late] == [
        (f.corner, f.laps, f.loss_s) for f in blind.findings if f.kind is FindingKind.LATE_BRAKING
    ]


@shared
def test_what_the_race_cannot_tell_stays_uncertain(race: RaceResult) -> None:
    session = race.session("car04")
    assert {lap.kind for lap in race.traffic("car04")[1:]} == {LapKind.INFLUENCED}
    diagnosis = diagnose_session(session)
    near = [f for f in diagnosis.findings if f.kind is FindingKind.NEARBY_CAR]
    assert near
    assert all("incertaine" in finding.title for finding in near)


@shared
def test_the_report(race: RaceResult, tmp_path: Path) -> None:
    report = engineer_report(race.session("car03"))
    report.export(tmp_path)
    schema = json.loads((SCHEMAS / "report.schema.json").read_text(encoding="utf-8"))
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)
    text = report.markdown()
    assert "tours de course" in text
    # The race saw the traffic: a certain cause, that asks nothing from the driver.
    known = text.split("## Causes détectées")[1].split("## Causes incertaines")[0]
    assert "vitesse réduite derrière une autre voiture" in known
    assert "ce n'est pas une erreur de pilotage" in known
    advice = text.split("## Recommandations")[1].split("## Avertissements")[0]
    assert "derrière une autre voiture" not in advice
    schema = json.loads((SCHEMAS / "diagnosis.schema.json").read_text(encoding="utf-8"))
    diagnose_session(race.session("car03")).export(tmp_path)
    data = json.loads((tmp_path / "diagnosis.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)


@shared
def test_a_car_without_a_flying_lap(race: RaceResult) -> None:
    with pytest.raises(ConfigurationError, match="aucun tour lancé"):
        race.session("car06")


def test_a_lone_car_is_judged_as_in_a_session() -> None:
    race = RaceSimulation("oval", 3, 6, telemetry=True)
    race.add_entry("touring_race", "racer_bold", 1)
    result = race.run()
    session = result.session("car01")
    assert all(traffic.kind is LapKind.FREE for traffic in result.traffic("car01"))
    diagnosis = diagnose_session(session)
    blind = diagnose_session(dataclasses.replace(session, influences=None))
    assert diagnosis.findings == blind.findings
    assert diagnosis.notes == blind.notes
