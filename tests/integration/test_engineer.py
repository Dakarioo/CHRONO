"""The report of the virtual engineer: what it says, and what it refuses to say."""

from __future__ import annotations

import dataclasses
import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from chrono import SessionResult, load_track, load_vehicle
from chrono.analysis import explain_session
from chrono.core.errors import ConfigurationError
from chrono.diagnostics import diagnose_session, diagnose_setup
from chrono.engineer import Certainty, EngineerReport, Verdict, engineer_report
from chrono.engineer.engineer import format_time
from chrono.engineer.report import Book

Driven = Callable[..., SessionResult]
OLD = Path(__file__).parents[1] / "data" / "v0.2.0" / "session"
SECTIONS = (
    "session",
    "performance",
    "drivers",
    "sectors",
    "corners",
    "losses",
    "causes",
    "uncertain",
    "recommendations",
    "experiments",
)


def check(report: EngineerReport) -> None:
    """Every number of every sentence comes from a measure or a diagnostic that is quoted."""
    assert tuple(section.id for section in report.sections) == SECTIONS
    measures = {item.id: item for item in report.measures}
    sources = {item.ref: item for item in report.sources}
    assert len(measures) == len(report.measures)
    assert len(sources) == len(report.sources)
    statements = [s for section in report.sections for s in section.statements]
    statements += [conclusion.reason for conclusion in report.conclusions]
    for section in report.sections:
        assert section.statements
    for statement in statements:
        assert set(statement.measures) <= set(measures)
        assert set(statement.sources) <= set(sources)
        for name in statement.measures:
            assert measures[name].text in statement.text
        rest = statement.text
        for conclusion in report.conclusions:
            rest = rest.replace(conclusion.label, "")
        # The longest first: a count may also be found inside a time.
        for text in sorted((measures[name].text for name in statement.measures), key=len)[::-1]:
            rest = rest.replace(text, "", 1)
        # What remains: names of sectors and corners, and sizes quoted from an experiment.
        rest = re.sub(r"\bS\d+\b|[Vv]irages? [\d, et]+", "", rest)
        # The reason of a refusal is quoted as it is.
        if re.search(r"\d", rest) and statement.certainty is not Certainty.MISSING:
            assert statement.sources, statement.text
    for name in ("recommendations", "experiments"):
        for statement in report.section(name).statements:
            assert statement.sources or statement.certainty is not Certainty.HYPOTHESIS
    assert json.dumps(report.summary(), allow_nan=False)


def test_no_problem(driven: Driven) -> None:
    report = engineer_report(driven("touring_race", "technical", "reference", 6))
    check(report)
    assert report.conclusions[0].verdict is Verdict.NO_PROBLEM
    assert report.sources == ()
    for name in ("recommendations", "experiments"):
        (only,) = report.section(name).statements
        assert "aucun problème n'est justifié" in only.text
    assert "Une seule session" in report.section("drivers").statements[0].text


def test_a_single_problem(driven: Driven) -> None:
    session = driven("touring_race", "technical", "reference", 6, ("braking_bias_s", -0.15))
    report = engineer_report(session)
    check(report)
    assert report.conclusions[0].verdict is Verdict.PROBLEMS
    (cause,) = report.section("causes").statements
    assert "freinage trop précoce" in cause.text
    assert cause.certainty is Certainty.ESTABLISHED
    (advice,) = report.section("recommendations").statements
    assert advice.certainty is Certainty.HYPOTHESIS
    assert set(cause.sources) == set(advice.sources)
    (trial,) = report.section("experiments").statements
    assert "Retarder le freinage" in trial.text


def test_several_problems_and_their_causes(driven: Driven) -> None:
    session = driven("touring_race", "technical", "erratic", 12)
    causes = explain_session(session)
    report = engineer_report(session, counterfactuals=[causes])
    check(report)
    assert len({item.kind for item in report.sources}) == 4
    assert any("ne s'additionnent pas" in s.text for s in report.section("uncertain").statements)
    assert any("interagissent" in text for text in report.warnings)
    ranks = [s.text.count("d'abord") for s in report.section("recommendations").statements]
    assert ranks[0] == 1
    assert sum(ranks) == 1


def test_several_drivers(driven: Driven) -> None:
    sessions = [
        driven("touring_race", "technical", name, laps)
        for name, laps in (("cautious", 10), ("reference", 6))
    ]
    report = engineer_report(sessions)
    check(report)
    (gap,) = report.section("drivers").statements
    assert gap.certainty is Certainty.ESTABLISHED
    assert "Granit" in gap.text
    assert "Métronome" in gap.text
    assert [item.label for item in report.conclusions] == ["Granit", "Métronome"]
    twice = engineer_report([sessions[1], sessions[1]])
    check(twice)
    assert twice.conclusions[0].label.endswith("(1)")
    assert "hasard" in twice.section("drivers").statements[0].text


def test_incompatible_sessions_are_refused_in_words(driven: Driven) -> None:
    report = engineer_report(
        [
            driven("touring_race", "technical", "reference", 6),
            driven("touring_race", "oval", "cautious", 3),
        ]
    )
    check(report)
    (refusal,) = report.section("drivers").statements
    assert "comparaison refusée" in refusal.text
    assert refusal.certainty is Certainty.MISSING


def test_too_few_laps_to_conclude(driven: Driven) -> None:
    report = engineer_report(
        driven("touring_race", "technical", "reference", 3, ("braking_bias_s", -0.15))
    )
    check(report)
    assert report.conclusions[0].verdict is Verdict.INSUFFICIENT
    (advice,) = report.section("recommendations").statements
    assert "enregistrer d'abord" in advice.text
    assert advice.certainty is Certainty.MISSING
    assert "aucune expérience" in report.section("experiments").statements[0].text
    assert "aucune cause établie" in report.section("causes").statements[0].text


def test_no_valid_lap(driven: Driven) -> None:
    session = driven("touring_race", "technical", "erratic", 12)
    lost = dataclasses.replace(session, laps=tuple(lap for lap in session.laps if not lap.valid))
    report = engineer_report([lost, driven("touring_race", "technical", "reference", 6)])
    check(report)
    assert report.conclusions[0].verdict is Verdict.INSUFFICIENT
    assert "aucun tour valide" in report.conclusions[0].reason.text
    assert "Moins de deux sessions" in report.section("drivers").statements[0].text


def test_an_old_export_without_the_engine_nor_the_corners() -> None:
    report = engineer_report(OLD)
    check(report)
    assert report.conclusions[0].verdict is Verdict.INSUFFICIENT
    assert "virages inconnus" in report.conclusions[0].reason.text
    assert any("meilleur tour pris en référence" in text for text in report.warnings)


def test_incomplete_telemetry(driven: Driven, tmp_path: Path) -> None:
    session = driven("touring_race", "technical", "cautious", 10)
    session.export(tmp_path)
    report = engineer_report(tmp_path)
    check(report)
    assert report.conclusions[0].verdict is Verdict.INSUFFICIENT
    assert any("télémétrie disponible pour 1 tours" in text for text in report.warnings)


def test_given_diagnoses_and_setup(driven: Driven) -> None:
    session = driven("prototype", "oval", "reference", 5)
    setup = diagnose_setup(load_vehicle("prototype"), load_track("oval"), session=session)
    diagnosis = diagnose_session(session, "best")
    report = engineer_report(session, diagnoses=[diagnosis], setup=setup)
    check(report)
    advice = report.section("recommendations").statements
    assert any("essayer un autre réglage" in item.text for item in advice)
    assert all("garanti" not in item.text for item in advice)
    losses = report.section("losses").statements[0]
    assert report.measure(losses.measures[0]).value == diagnosis.gap_s


def test_the_two_exports(driven: Driven, tmp_path: Path) -> None:
    session = driven("touring_race", "technical", "erratic", 12)
    report = engineer_report(session)
    report.export(tmp_path)
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert (data["format"], data["version"]) == ("chrono-engineer-report", "1.0.0")
    assert data["sessions"][0]["run_id"] == session.session_id
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    for section in report.sections:
        assert f"## {section.title}" in text
    quoted = set(re.findall(r"\b[MDPIC]\d{3}\b", text))
    assert quoted == {m.id for m in report.measures} | {s.ref for s in report.sources}
    assert "—" not in text
    assert (
        report.source("D001").to_dict()["content"]["id"] == data["diagnostics"][0]["content"]["id"]
    )


def test_a_number_without_a_measure_is_refused() -> None:
    with pytest.raises(ValueError, match="nombre sans mesure"):
        Book.say("Perte de 3 dixièmes.")
    book = Book()
    first = book.measure("temps", 1.0, "s", "a", "x")
    assert book.measure("temps", 1.0, "s", "a", "x") is first
    assert book.measure("temps", 1.0, "s", "a", "y") is not first


def test_lap_times_in_words() -> None:
    assert format_time(64.5394) == "1 min 04,539 s"
    assert format_time(59.9996) == "1 min 00,000 s"
    assert format_time(9.5) == "09,500 s"


def test_nothing_to_report() -> None:
    with pytest.raises(ConfigurationError, match="au moins une session"):
        engineer_report([])
