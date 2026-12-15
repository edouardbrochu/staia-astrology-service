"""Chart data returned next to the text of the chat tool results."""

from __future__ import annotations

import json
from pathlib import Path

from app.application.chart_payloads import CHART_ASPECTS, CHART_PLANETS
from app.infrastructure.compute_runtime import _run_compute_task
from app.models.responses import (
    CompositeResult,
    CompositeWheelChart,
    LookupProfileResult,
    NatalSignsChart,
    NatalWheelChart,
    SynastryResult,
    TransitPeriodResult,
)

CHART_SYSTEM = {"zodiac": "western", "house_system": "placidus"}
ME = {"year": 1994, "month": 8, "day": 12, "hour": 21, "minute": 40, "latitude": 51.5074, "longitude": -0.1278, "timezone": "Europe/London"}
SAM = {"year": 1993, "month": 4, "day": 3, "hour": 7, "minute": 15, "latitude": 53.4808, "longitude": -2.2426, "timezone": "Europe/London"}


def _result(task: str, payload: dict) -> dict:
    outcome = _run_compute_task(task, payload, enqueued_at=0)
    assert outcome["ok"], outcome
    return outcome["result"]


def _aspect_rows(text: str, title: str) -> set[str]:
    section = text.split(f"{title} · closest first (* closest of kind)\n", 1)[1].split("\n\n", 1)[0]
    return {line.split(" ", 1)[1].replace("*", "") for line in section.splitlines()}


def _aspect_row(aspect) -> str:
    codes = {"conjunction": "conj", "opposition": "opp", "trine": "tri", "square": "sq", "sextile": "sxt"}
    return f"{aspect.planet1.title()} {codes[aspect.aspect]} {aspect.planet2.title()}"


def test_lookup_profile_chart_is_the_natal_wheel():
    result = LookupProfileResult.model_validate(_result("lookup_profile", {**ME, "chart_system": CHART_SYSTEM}))

    chart = result.chart
    assert isinstance(chart, NatalWheelChart)
    assert result.text.startswith("CHART_SYSTEM: western_tropical_placidus")
    assert [planet.name for planet in chart.planets] == list(CHART_PLANETS)
    sun = next(planet for planet in chart.planets if planet.name == "sun")
    assert sun.longitude == 139.9  # 19° Leo
    assert chart.ascendant == chart.house_cusps[0] == 2.25  # 2° Aries
    assert chart.midheaven == chart.house_cusps[9] == 270.86  # 0° Capricorn
    # The connections are the planet-to-planet natal aspects the model reads.
    assert chart.aspects
    for aspect in chart.aspects:
        assert aspect.planet1 in CHART_PLANETS and aspect.planet2 in CHART_PLANETS and aspect.aspect in CHART_ASPECTS
        assert _aspect_row(aspect) in _aspect_rows(result.text, "Natal")


def test_lookup_profile_without_birth_time_draws_signs_only():
    lisbon = {"latitude": 38.72, "longitude": -9.14, "timezone": "Europe/Lisbon", "birth_time_known": False, "chart_system": CHART_SYSTEM}
    maya = LookupProfileResult.model_validate(_result("lookup_profile", {"year": 1996, "month": 7, "day": 30, **lisbon}))
    moon_turns = LookupProfileResult.model_validate(_result("lookup_profile", {"year": 1996, "month": 7, "day": 28, **lisbon}))

    assert isinstance(maya.chart, NatalSignsChart)
    signs = {planet.name: planet.signs for planet in maya.chart.planets}
    assert list(signs) == list(CHART_PLANETS)
    assert (signs["sun"], signs["moon"]) == (["leo"], ["aquarius"])
    # The Moon went from Sagittarius into Capricorn that day: both on the wheel,
    # neither in the text the model reads.
    assert isinstance(moon_turns.chart, NatalSignsChart)
    turning = {planet.name: planet.signs for planet in moon_turns.chart.planets}
    assert turning["moon"] == ["sagittarius", "capricorn"]
    assert "Moon in" not in moon_turns.text
    assert "Sun in Leo" in moon_turns.text


def test_transit_period_chart_lists_planet_transits_with_their_windows():
    result = TransitPeriodResult.model_validate(
        _result("transit_period", {**ME, "start_date": "2026-11-16", "end_date": "2026-12-15", "chart_system": CHART_SYSTEM})
    )

    assert (result.chart.start_date, result.chart.end_date) == ("2026-11-16", "2026-12-15")
    assert result.chart.transits
    for transit in result.chart.transits:
        assert transit.transit_planet in CHART_PLANETS and transit.natal_planet in CHART_PLANETS
        assert transit.aspect in CHART_ASPECTS
        assert transit.start_date <= transit.exact_date <= transit.end_date
    venus_jupiter = next(t for t in result.chart.transits if (t.transit_planet, t.aspect, t.natal_planet) == ("venus", "conjunction", "jupiter"))
    assert venus_jupiter.exact_date == "2026-12-14"


def test_synastry_chart_has_the_score_and_planet_aspects():
    result = SynastryResult.model_validate(
        _result("synastry", {
            "person1": ME, "person2": SAM, "person1_label": "Jo", "person2_label": "Sam", "chart_system": CHART_SYSTEM,
        })
    )

    assert "COMPATIBILITY: 73%" in result.text
    assert "Mars tri Saturn" in _aspect_rows(result.text, "Jo / Sam synastry")
    reverse = _result("synastry", {
        "person1": SAM, "person2": ME, "person1_label": "Sam", "person2_label": "Jo", "chart_system": CHART_SYSTEM,
    })
    assert "Saturn tri Mars" in _aspect_rows(reverse["text"], "Sam / Jo synastry")
    assert result.chart.score == 73
    for aspect in result.chart.aspects:
        assert aspect.person1_planet in CHART_PLANETS and aspect.person2_planet in CHART_PLANETS
        assert aspect.aspect in CHART_ASPECTS
    assert any(
        (a.person1_planet, a.aspect, a.person2_planet, a.orb) == ("mars", "trine", "saturn", 0.6)
        for a in result.chart.aspects
    )


def test_composite_chart_is_a_wheel_of_the_midpoints():
    result = CompositeResult.model_validate(
        _result("composite", {"person1": ME, "person2": SAM, "chart_system": CHART_SYSTEM})
    )

    chart = result.chart
    assert isinstance(chart, CompositeWheelChart)
    assert result.text.startswith("CHART_SYSTEM: western_tropical_placidus")
    assert [planet.name for planet in chart.planets] == list(CHART_PLANETS)
    venus = next(planet for planet in chart.planets if planet.name == "venus")
    assert venus.longitude == 98.11  # 8° Cancer
    assert chart.ascendant == chart.house_cusps[0] == 17.35
    for aspect in chart.aspects:
        assert _aspect_row(aspect) in _aspect_rows(result.text, "Composite")


def test_composite_without_a_birth_time_draws_signs_only():
    no_time = {**SAM, "birth_time_known": False}
    result = CompositeResult.model_validate(
        _result("composite", {"person1": ME, "person2": no_time, "chart_system": CHART_SYSTEM})
    )

    assert result.chart.type == "composite_signs"
    signs = {planet.name: planet.signs for planet in result.chart.planets}
    assert list(signs) == list(CHART_PLANETS)
    # Planets in one sign in every possible composite are the ones the text names.
    for name, planet_signs in signs.items():
        assert (f"{name.title()} in " in result.text) == (len(planet_signs) == 1)


def test_app_contract_fixture_chart_matches_the_service_model():
    """The chart in the app's stream.tool fixture is what this service sends."""
    fixture = Path(__file__).resolve().parents[3] / "test/fixtures/contracts/chat_sse_tool_chart_event.json"
    envelope = json.loads(json.loads(fixture.read_text())["data"])

    NatalWheelChart.model_validate(envelope["data"]["artifact"]["chart"])
