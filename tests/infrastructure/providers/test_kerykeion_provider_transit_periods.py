"""Transit periods over short and long date ranges."""

from __future__ import annotations

import time
from datetime import date, timedelta

from app.infrastructure.compute_runtime import _run_compute_task

ME = {"year": 1994, "month": 8, "day": 12, "hour": 21, "minute": 40, "latitude": 51.5074, "longitude": -0.1278, "timezone": "Europe/London"}
CHART_SYSTEM = {"zodiac": "western", "house_system": "placidus"}


def _transits(start: str, end: str) -> list[dict]:
    outcome = _run_compute_task("transit_period", {**ME, "start_date": start, "end_date": end, "chart_system": CHART_SYSTEM}, time.time())
    assert outcome["ok"], outcome
    return outcome["result"]["chart"]["transits"]


def _keys(transits: list[dict]) -> set[str]:
    return {f"{t['transit_planet']} {t['aspect']} {t['natal_planet']}" for t in transits}


def test_a_single_day_lists_the_transits_active_that_day():
    day = _transits("2026-11-16", "2026-11-16")

    assert "mars square pluto" in _keys(day)  # exact that day (0.7°)
    assert all(t["start_date"] == t["end_date"] == "2026-11-16" for t in day)


def test_a_week_keeps_transits_active_the_whole_week():
    week = _transits("2026-11-16", "2026-11-22")
    month = _transits("2026-11-16", "2026-12-15")

    # Active all week, so the old 80% background rule dropped them from the week.
    assert {"mars square pluto", "venus square uranus"} <= _keys(week)
    # Every month transit that peaks inside the week is in the week too.
    assert _keys([t for t in month if t["exact_date"] <= "2026-11-22"]) <= _keys(week)


def test_a_long_period_still_skips_background_transits():
    month = _transits("2026-11-16", "2026-12-15")

    # Uranus trine Venus runs the whole month: background for a month, so skipped.
    assert "uranus trine venus" not in _keys(month)


def test_a_transit_that_comes_back_is_a_separate_period_each_time():
    year = [t for t in _transits("2027-01-01", "2027-12-31") if (t["transit_planet"], t["aspect"], t["natal_planet"]) == ("sun", "square", "sun")]

    # The Sun squares the natal Sun twice a year, about six months apart.
    assert [t["exact_date"][:7] for t in year] == ["2027-05", "2027-11"]
    assert all(t["start_date"] <= t["exact_date"] <= t["end_date"] for t in year)
    # Each pass lasts weeks, not the half year between them.
    assert all(date.fromisoformat(t["end_date"]) - date.fromisoformat(t["start_date"]) < timedelta(days=40) for t in year)


def test_transit_days_are_the_charts_local_days():
    # Auckland in January is UTC+13, so local noon falls on the previous UTC day.
    auckland = {**ME, "latitude": -36.85, "longitude": 174.76, "timezone": "Pacific/Auckland"}
    outcome = _run_compute_task("transit_period", {**auckland, "start_date": "2026-01-10", "end_date": "2026-01-10", "chart_system": CHART_SYSTEM}, time.time())
    day = outcome["result"]["chart"]["transits"]

    assert day
    assert all(t["start_date"] == t["end_date"] == t["exact_date"] == "2026-01-10" for t in day)


def test_dates_outside_the_ephemeris_are_rejected_as_input_errors():
    outcome = _run_compute_task("transit_period", {**ME, "start_date": "2160-01-01", "end_date": "2160-01-31", "chart_system": CHART_SYSTEM}, time.time())

    assert outcome["exception_type"] == "ValueError"
    assert outcome["message"] == "Transit dates must be between 1850-01-01 and 2149-12-31"


def test_a_day_the_timezone_skipped_returns_no_other_days():
    # Samoa skipped 2011-12-30 when it moved across the date line.
    apia = {**ME, "latitude": -13.83, "longitude": -171.76, "timezone": "Pacific/Apia"}
    outcome = _run_compute_task("transit_period", {**apia, "start_date": "2011-12-30", "end_date": "2011-12-30", "chart_system": CHART_SYSTEM}, time.time())

    assert outcome["result"]["chart"]["transits"] == []
