"""Transit periods over short and long date ranges."""

from __future__ import annotations

import re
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


def test_a_transit_running_past_the_range_keeps_its_own_dates_and_peak():
    week = _text("2026-12-26", "2027-01-01").splitlines()
    season = _text("2026-10-01", "2027-03-31").splitlines()

    # Before: "Mars opp Saturn: Dec26'26-Jan1'27 peak Jan1'27", the range's edges.
    assert "Mars opp Saturn: Dec2'26-Feb14'27 peak Jan10'27" in week
    # Every transit in both reads the same, whatever range was asked.
    season_transits = {line.split(":")[0] for line in season if " peak " in line}
    shared = [line for line in week if " peak " in line and line.split(":")[0] in season_transits]
    assert len(shared) >= 5
    assert set(shared) <= set(season)


def test_a_range_at_the_end_of_the_ephemeris_follows_transits_only_that_far():
    last_month = _text("2149-12-01", "2149-12-31")

    assert " peak " in last_month
    assert "'50" not in last_month  # nothing followed into 2150


def test_dates_outside_the_ephemeris_are_rejected_as_input_errors():
    outcome = _run_compute_task("transit_period", {**ME, "start_date": "2160-01-01", "end_date": "2160-01-31", "chart_system": CHART_SYSTEM}, time.time())

    assert outcome["exception_type"] == "ValueError"
    assert outcome["message"] == "Transit dates must be between 1850-01-01 and 2149-12-31"


def test_a_day_the_timezone_skipped_returns_no_other_days():
    # Samoa skipped 2011-12-30 when it moved across the date line.
    apia = {**ME, "latitude": -13.83, "longitude": -171.76, "timezone": "Pacific/Apia"}
    outcome = _run_compute_task("transit_period", {**apia, "start_date": "2011-12-30", "end_date": "2011-12-30", "chart_system": CHART_SYSTEM}, time.time())

    assert outcome["result"]["chart"]["transits"] == []

    # Followed back past the range, Venus opposite the Sun starts on the 31st, not the skipped 30th.
    after = _run_compute_task("transit_period", {**apia, "start_date": "2011-12-31", "end_date": "2012-01-10", "chart_system": CHART_SYSTEM}, time.time())
    assert "Venus opp Sun: Dec31'11-Jan12'12 peak Jan6'12" in after["result"]["text"]

    # Across the skipped day, a transit in orb on the 29th and the 31st is one window, not two.
    across = _run_compute_task("transit_period", {**apia, "start_date": "2011-12-25", "end_date": "2012-01-05", "chart_system": CHART_SYSTEM}, time.time())
    windows = across["result"]["chart"]["transits"]
    assert windows
    assert not any(a["end_date"] == "2011-12-29" and b["start_date"] == "2011-12-31" and _keys([a]) == _keys([b]) for a in windows for b in windows)


def test_a_transit_followed_across_a_clock_change_keeps_its_first_day():
    # Kwajalein moved its clock back a day in 1969: Sep 30 noon came 47 hours after Sep 29 noon.
    kwajalein = {"year": 1961, "month": 10, "day": 7, "hour": 18, "minute": 0, "latitude": 8.72, "longitude": 167.73, "timezone": "Pacific/Kwajalein"}
    outcome = _run_compute_task("transit_period", {**kwajalein, "start_date": "1969-10-01", "end_date": "1969-10-10", "chart_system": CHART_SYSTEM}, time.time())

    assert "Sun conj Sun: Sep30-Oct14 peak Oct6" in outcome["result"]["text"]


def _text(start: str, end: str) -> str:
    outcome = _run_compute_task("transit_period", {**ME, "start_date": start, "end_date": end, "chart_system": CHART_SYSTEM}, time.time())
    assert outcome["ok"], outcome
    return outcome["result"]["text"]


def test_a_long_range_says_weaker_transits_were_left_out():
    half_year = _text("2026-12-11", "2027-06-01")
    week = _text("2026-11-16", "2026-11-22")

    assert re.search(r"^Strongest 60 of \d{3} shown; the rest still occur \(shorter range lists more\)\.$", half_year, re.M)
    assert "Strongest" not in week


NEW_YORK = {"year": 1990, "month": 6, "day": 15, "hour": 14, "minute": 30, "latitude": 40.71, "longitude": -74.0, "timezone": "America/New_York"}


def _new_york(start: str, end: str, chart_system: dict) -> dict:
    outcome = _run_compute_task("transit_period", {**NEW_YORK, "start_date": start, "end_date": end, "chart_system": chart_system}, time.time())
    assert outcome["ok"], outcome
    return outcome["result"]


def test_vedic_transits_use_sidereal_positions_for_both_charts():
    month = _new_york("2026-12-01", "2026-12-31", {"zodiac": "vedic", "house_system": "whole_sign"})["text"].splitlines()

    assert month[0] == "CHART_SYSTEM: vedic_sidereal_lahiri_whole_sign"
    assert {"Mercury opp Mercury: Dec5-15 peak Dec10", "Venus conj Pluto: Dec15-31 peak Dec23"} <= set(month)


def test_long_ranges_are_sampled_weekly_then_monthly_from_the_first_day():
    def chart_transit(result: dict, transit_planet: str, aspect: str, natal_planet: str) -> dict:
        return next(t for t in result["chart"]["transits"] if (t["transit_planet"], t["aspect"], t["natal_planet"]) == (transit_planet, aspect, natal_planet))

    weekly = _new_york("2027-01-01", "2028-06-30", CHART_SYSTEM)
    monthly = _new_york("2026-01-01", "2033-12-31", CHART_SYSTEM)

    # The app chart keeps the range's view, so its dates are sample days: Jan 1 plus whole weeks, or plus 30 days.
    assert chart_transit(weekly, "saturn", "square", "uranus") == {
        "transit_planet": "saturn", "aspect": "square", "natal_planet": "uranus",
        "start_date": "2027-01-01", "end_date": "2027-03-05", "exact_date": "2027-01-01", "exact_orb": 0.2,
    }
    assert chart_transit(monthly, "jupiter", "conjunction", "jupiter") == {
        "transit_planet": "jupiter", "aspect": "conjunction", "natal_planet": "jupiter",
        "start_date": "2026-01-01", "end_date": "2026-05-01", "exact_date": "2026-04-01", "exact_orb": 0.12,
    }
