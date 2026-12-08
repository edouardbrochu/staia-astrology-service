"""Tests for KerykeionProvider synastry score calculation."""

import time

import pytest

from app.config.astrology_presets import DetailLevel, get_preset
from app.config.chart_system import HouseSystem, Zodiac, chart_system_config
from app.domain.models import BirthData
from app.infrastructure.compute_runtime import _run_compute_task
from app.infrastructure.providers.kerykeion_provider import KerykeionProvider

DEFAULT_CHART_SYSTEM = chart_system_config(Zodiac.WESTERN, HouseSystem.PLACIDUS)


class TestKerykeionProviderSynastryScore:
    """Tests for calculate_synastry returning relationship_score."""

    @pytest.fixture
    def provider(self) -> KerykeionProvider:
        """Create a KerykeionProvider instance."""
        return KerykeionProvider(
            config=get_preset(DetailLevel.CORE),
            chart_system=DEFAULT_CHART_SYSTEM,
        )

    @pytest.fixture
    def person1_data(self) -> BirthData:
        """Birth data for person 1."""
        return BirthData(
            year=1990,
            month=3,
            day=15,
            hour=14,
            minute=30,
            latitude=40.7128,
            longitude=-74.0060,
            timezone="America/New_York",
        )

    @pytest.fixture
    def person2_data(self) -> BirthData:
        """Birth data for person 2."""
        return BirthData(
            year=1992,
            month=7,
            day=22,
            hour=10,
            minute=15,
            latitude=34.0522,
            longitude=-118.2437,
            timezone="America/Los_Angeles",
        )

    def test_calculate_synastry_returns_relationship_score(
        self, provider: KerykeionProvider, person1_data: BirthData, person2_data: BirthData
    ):
        """calculate_synastry returns synastry with relationship_score."""
        chart1 = provider.calculate_natal_chart(person1_data)
        chart2 = provider.calculate_natal_chart(person2_data)

        synastry = provider.calculate_synastry(chart1, chart2)

        assert synastry.relationship_score is not None
        assert hasattr(synastry.relationship_score, "score_value")
        assert hasattr(synastry.relationship_score, "is_destiny_sign")

    def test_relationship_score_value_is_int(
        self, provider: KerykeionProvider, person1_data: BirthData, person2_data: BirthData
    ):
        """relationship_score.score_value is an integer."""
        chart1 = provider.calculate_natal_chart(person1_data)
        chart2 = provider.calculate_natal_chart(person2_data)

        synastry = provider.calculate_synastry(chart1, chart2)

        assert isinstance(synastry.relationship_score.score_value, int)

    def test_relationship_score_is_destiny_sign_is_bool(
        self, provider: KerykeionProvider, person1_data: BirthData, person2_data: BirthData
    ):
        """relationship_score.is_destiny_sign is a boolean."""
        chart1 = provider.calculate_natal_chart(person1_data)
        chart2 = provider.calculate_natal_chart(person2_data)

        synastry = provider.calculate_synastry(chart1, chart2)

        assert isinstance(synastry.relationship_score.is_destiny_sign, bool)

    def test_calculate_synastry_still_returns_aspects(
        self, provider: KerykeionProvider, person1_data: BirthData, person2_data: BirthData
    ):
        """calculate_synastry maintains aspects alongside relationship_score."""
        chart1 = provider.calculate_natal_chart(person1_data)
        chart2 = provider.calculate_natal_chart(person2_data)

        synastry = provider.calculate_synastry(chart1, chart2)

        # Should still have aspects
        assert hasattr(synastry, "aspects")
        assert isinstance(synastry.aspects, list)
        # Should have some aspects for different birth dates
        assert len(synastry.aspects) > 0


def test_compatibility_counts_moon_moon_aspects():
    """The score counts the Moon–Moon trine Kerykeion's own score skips, as Discepolo does."""
    london = {"year": 1985, "month": 11, "day": 2, "hour": 8, "minute": 5, "latitude": 51.5074, "longitude": -0.1278, "timezone": "Europe/London"}
    paris = {"year": 1988, "month": 5, "day": 9, "hour": 19, "minute": 40, "latitude": 48.8566, "longitude": 2.3522, "timezone": "Europe/Paris"}
    payload = {"person1": london, "person2": paris, "chart_system": {"zodiac": "western", "house_system": "placidus"}}

    result = _run_compute_task("synastry", payload, time.time())["result"]

    # 25 points; Kerykeion's score gave 21 (84%) without the Moon–Moon trine.
    assert result["chart"]["score"] == 91
    assert "COMPATIBILITY: 91%" in result["text"]


def test_pair_with_no_scored_contact_shows_25_percent():
    """A pair with no scored contact is in Discepolo's lowest band, not 0% compatible."""
    new_york = {"latitude": 40.7128, "longitude": -74.006, "timezone": "America/New_York", "minute": 0}
    person1 = {"year": 1966, "month": 3, "day": 14, "hour": 11, **new_york}
    person2 = {"year": 1969, "month": 1, "day": 28, "hour": 13, **new_york}
    payload = {"person1": person1, "person2": person2, "chart_system": {"zodiac": "western", "house_system": "placidus"}}

    result = _run_compute_task("synastry", payload, time.time())["result"]

    assert result["chart"]["score"] == 25
    assert "COMPATIBILITY: 25%" in result["text"]
