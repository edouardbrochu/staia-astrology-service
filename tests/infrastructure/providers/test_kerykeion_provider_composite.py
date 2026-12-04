"""Tests for KerykeionProvider composite charts."""

from app.config.astrology_presets import DetailLevel, get_preset
from app.config.chart_system import HouseSystem, Zodiac, chart_system_config
from app.domain.models import BirthData
from app.infrastructure.providers.kerykeion_provider import KerykeionProvider


def test_composite_midpoint_at_zero_aries_is_calculated():
    """Positions mirrored around 0° Aries (350° and 10°) give a 0° Aries midpoint."""
    provider = KerykeionProvider(
        config=get_preset(DetailLevel.CORE),
        chart_system=chart_system_config(Zodiac.WESTERN, HouseSystem.PLACIDUS),
    )
    birth_data = BirthData(
        year=1990,
        month=3,
        day=15,
        hour=14,
        minute=30,
        latitude=40.7128,
        longitude=-74.0060,
        timezone="America/New_York",
    )
    chart1 = provider.calculate_natal_chart(birth_data)
    chart2 = provider.calculate_natal_chart(birth_data)
    chart1.provider_data.sun.abs_pos = 350.0
    chart2.provider_data.sun.abs_pos = 10.0

    composite = provider.calculate_composite(chart1, chart2)

    assert composite.planets["sun"]["sign"] == "Ari"
    assert composite.planets["sun"]["abs_pos"] == 0.0
