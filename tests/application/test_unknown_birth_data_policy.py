from datetime import date

from app.application.compatibility_service import RelationshipService
from app.application.profile_service import ProfileService
from app.application.transit_period_service import TransitPeriodService
from app.domain.models import (
    BirthData,
    CompositeChart,
    NatalChart,
    RelationshipScore,
    Synastry,
    Transit,
    TransitPeriodResult,
)
from app.domain.ports import IAstrologyProvider


class FakeProvider(IAstrologyProvider):
    def __init__(self):
        self.chart_calls: list[BirthData] = []

    def calculate_natal_chart(self, birth_data: BirthData) -> NatalChart:
        self.chart_calls.append(birth_data)
        moon_sign = "Cancer" if len(self.chart_calls) % 2 else "Leo"
        return NatalChart(
            birth_data=birth_data,
            chart_system={"id": "western_tropical_placidus"},
            planets={
                "sun": {"name": "Sun", "sign": "Aries", "position": 1, "abs_pos": 1, "house": "first_house"},
                "moon": {"name": "Moon", "sign": moon_sign, "position": 2, "abs_pos": 92 if moon_sign == "Cancer" else 122, "house": "second_house"},
            },
            houses={"first_house": {"name": "First House", "sign": "Aries"}},
            points={"ascendant": {"name": "Ascendant", "sign": "Libra", "position": 3}},
            aspects=[
                {"p1_name": "Sun", "p2_name": "Moon", "aspect": "conjunction", "orbit": 1.0},
            ],
        )

    def calculate_transits(self, natal_chart, transit_date):
        return Transit(
            date=transit_date,
            planets={},
            points={},
            aspects_to_natal=[],
            current_sky_aspects=[],
        )

    def calculate_synastry(self, chart1: NatalChart, chart2: NatalChart) -> Synastry:
        return Synastry(
            chart1=chart1,
            chart2=chart2,
            aspects=[
                {"p1_name": "Sun", "p2_name": "Moon", "aspect": "trine", "orbit": 2.0},
            ],
            relationship_score=RelationshipScore(score_value=10, is_destiny_sign=False),
        )

    def calculate_composite(self, chart1: NatalChart, chart2: NatalChart) -> CompositeChart:
        return CompositeChart(
            chart_system=chart1.chart_system,
            planets={
                "sun": chart1.planets["sun"],
                "moon": chart2.planets["moon"],
            },
            houses=chart1.houses,
            points=chart1.points,
            aspects=chart1.aspects,
        )

    def calculate_transit_periods(self, natal_chart: NatalChart, start_date: date, end_date: date):
        return TransitPeriodResult(start_date=start_date, end_date=end_date, aspects=[], followed_aspects=[], total_aspects=0)


def test_safe_unknown_birth_data_filters_natal_chart_to_stable_signs_and_note():
    provider = FakeProvider()
    service = ProfileService(provider=provider)

    result = service.lookup_profile_tool_result(
        BirthData(
            year=1990,
            month=1,
            day=1,
            birth_time_known=False,
            birth_location_known=True,
            timezone="Europe/London",
        ),
        subject_label="the user",
    )

    # The app's wheel: each planet's sign, two when it changed sign in the window.
    assert result["chart"] == {
        "type": "natal_signs",
        "planets": [{"name": "sun", "signs": ["aries"]}, {"name": "moon", "signs": ["cancer", "leo"]}],
    }
    assert result["text"].splitlines() == [
        "CHART_SYSTEM: western_tropical_placidus",
        "NOTE: birth time for the user is unknown; ascendant, houses, house placements, points, exact degrees, aspects, transit aspects, and exact orbs were omitted.",
        "",
        "PLANETS",
        "Sun in Aries",
    ]


def test_safe_unknown_birth_data_unknown_location_preserves_midnight_birth_time():
    provider = FakeProvider()
    service = ProfileService(provider=provider)

    service.lookup_profile_tool_result(
        BirthData(
            year=1990,
            month=1,
            day=1,
            hour=0,
            minute=15,
            birth_time_known=True,
            birth_location_known=False,
        ),
        subject_label="the user",
    )

    start_boundary = provider.chart_calls[0]
    end_boundary = provider.chart_calls[1]
    assert (
        start_boundary.year,
        start_boundary.month,
        start_boundary.day,
        start_boundary.hour,
        start_boundary.minute,
    ) == (1989, 12, 31, 10, 15)
    assert (
        end_boundary.year,
        end_boundary.month,
        end_boundary.day,
        end_boundary.hour,
        end_boundary.minute,
    ) == (1990, 1, 1, 12, 15)


def test_safe_unknown_birth_data_adds_synastry_caution_without_filtering_content():
    service = RelationshipService(provider=FakeProvider())

    text = service.synastry_tool_result(
        BirthData(year=1990, month=1, day=1, birth_time_known=False),
        BirthData(year=1991, month=1, day=1, birth_location_known=False),
        person1_label="the user",
        person2_label="Maya",
    )["text"]

    assert text.startswith(
        "CHART_SYSTEM: western_tropical_placidus\n"
        "NOTE: birth time for the user is unknown; birth location for Maya is unknown; "
        "some time-sensitive synastry may be less precise."
    )
    assert "COMPATIBILITY:" in text
    assert "the user / Maya synastry · closest first" in text


def test_synastry_keeps_slashes_in_profile_names():
    text = RelationshipService(provider=FakeProvider()).synastry_tool_result(
        BirthData(year=1990, month=1, day=1, birth_time_known=False),
        BirthData(year=1991, month=1, day=1),
        person1_label="Alex / work",
        person2_label="Alex work",
    )["text"]

    assert 'birth time for "Alex / work" is unknown' in text
    assert '"Alex / work" / Alex work synastry' in text


def test_synastry_disambiguates_identical_names_in_the_heading_and_caution():
    text = RelationshipService(provider=FakeProvider()).synastry_tool_result(
        BirthData(year=1990, month=1, day=1),
        BirthData(year=1991, month=1, day=1, birth_time_known=False),
        person1_label="Sam",
        person2_label="Sam",
    )["text"]

    assert "birth time for Person2 is unknown" in text
    assert "Person1 / Person2 synastry · closest first (* closest of kind)\n1 Sun tri* Moon" in text


def test_safe_unknown_birth_data_adds_transit_caution_without_filtering_content():
    service = TransitPeriodService(provider=FakeProvider())

    text = service.transit_period_tool_result(
        BirthData(year=1990, month=1, day=1, birth_time_known=False),
        "2026-01-01",
        "2026-01-07",
        subject_label="the user",
    )["text"]

    assert text.splitlines() == [
        "CHART_SYSTEM: western_tropical_placidus",
        "NOTE: birth time for the user is unknown; exact transit timing may be less precise.",
        "",
        "TRANSITS 2026-01-01 to 2026-01-07",
    ]


def test_signs_crossed_lists_every_sign_in_order_including_backwards():
    from app.application.unknown_birth_data_policy import _signs_crossed

    assert _signs_crossed(10, 20) == ["aries"]
    assert _signs_crossed(58, 92) == ["taurus", "gemini", "cancer"]  # the Moon over 50 hours
    assert _signs_crossed(31, 29) == ["taurus", "aries"]  # retrograde
    assert _signs_crossed(355, 5) == ["pisces", "aries"]  # across 0°


def test_signs_spanned_covers_nearby_longitudes_either_way_round():
    from app.application.unknown_birth_data_policy import _signs_spanned

    assert _signs_spanned([5, 355, 2]) == ["pisces", "aries"]
    assert _signs_spanned([40, 70, 50, 65]) == ["taurus", "gemini"]
    # Natal planets at 0-4° and 178-182° can be on either side of their
    # opposition: the midpoint is near 90° or near 270°, so no one run of signs.
    assert _signs_spanned([89, 271, 91, 93]) is None

def test_safe_unknown_birth_data_filters_composite_to_stable_signs_and_note():
    service = RelationshipService(provider=FakeProvider())

    result = service.composite_tool_result(
        BirthData(year=1990, month=1, day=1, hour=9, minute=0, timezone="Europe/London"),
        BirthData(year=1991, month=1, day=1, birth_time_known=False, timezone="Europe/London"),
        person1_label="the user",
        person2_label="Maya",
    )

    assert result["chart"]["type"] == "composite_signs"
    assert result["text"].splitlines() == [
        "CHART_SYSTEM: western_tropical_placidus",
        "NOTE: birth time for Maya is unknown; ascendant, houses, house placements, points, "
        "exact degrees, and aspects were omitted.",
        "",
        "COMPOSITE CHART",
        "",
        "PLANETS",
        "Sun in Aries",
    ]
