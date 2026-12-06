"""Tests for prompt-facing chart formatting shape."""

from app.core.llm_formatter import format_aspects, format_natal_chart, format_transit_periods


def test_format_natal_chart_keeps_points_out_of_planets_section():
    chart_data = {
        "natal_chart": {
            "planets": {
                "sun": {"name": "Sun", "sign": "Ari", "position": 15.0, "house": 1, "retrograde": False},
                "chiron": {"name": "Chiron", "sign": "Gem", "position": 2.0, "house": 11, "retrograde": False},
            },
            "points": {
                "ascendant": {"name": "Ascendant", "sign": "Leo", "position": 14.0, "house": 1, "retrograde": False},
                "medium_coeli": {"name": "Medium_Coeli", "sign": "Tau", "position": 3.0, "house": 10, "retrograde": False},
                "true_north_lunar_node": {
                    "name": "True_North_Lunar_Node",
                    "sign": "Aqu",
                    "position": 15.0,
                    "house": 7,
                    "retrograde": True,
                },
                "true_south_lunar_node": {
                    "name": "True_South_Lunar_Node",
                    "sign": "Leo",
                    "position": 15.0,
                    "house": 1,
                    "retrograde": True,
                },
            },
            "houses": {},
        },
        "aspects": {},
        "transits": {"date": "2025-01-15", "planets": {}, "points": {}},
    }

    result = format_natal_chart(chart_data)

    assert "PLANETS\nSun in Ari 15° (H1)\nChiron in Gem 2° (H11)\n" in result
    assert "POINTS\nAscendant in Leo 14° (H1)\nMidheaven in Tau 3° (H10)\nNorth Node in Aqu 15° (H7, Rx)\nSouth Node in Leo 15° (H1, Rx)" in result
    assert result.count("North Node in Aqu 15° (H7, Rx)") == 1
    assert result.count("South Node in Leo 15° (H1, Rx)") == 1


def test_format_natal_chart_surfaces_current_transit_points():
    chart_data = {
        "natal_chart": {
            "planets": {},
            "points": {},
            "houses": {},
        },
        "aspects": {},
        "transits": {
            "date": "2025-01-15",
            "planets": {
                "chiron": {"name": "Chiron", "sign": "Tau", "position": 10.0, "retrograde": False},
            },
            "points": {
                "medium_coeli": {"name": "Medium_Coeli", "sign": "Can", "position": 8.0, "retrograde": False},
                "true_north_lunar_node": {
                    "name": "True_North_Lunar_Node",
                    "sign": "Aqu",
                    "position": 15.0,
                    "retrograde": True,
                },
                "true_south_lunar_node": {
                    "name": "True_South_Lunar_Node",
                    "sign": "Leo",
                    "position": 15.0,
                    "retrograde": True,
                },
            },
        },
    }

    result = format_natal_chart(chart_data)

    assert "CURRENT TRANSITS" in result
    assert "Chiron in Tau 10°" in result
    assert "Midheaven in Can 8°" in result
    assert "North Node in Aqu 15° (Rx)" in result
    assert "South Node in Leo 15° (Rx)" in result


def test_format_aspects_groups_by_kind_strongest_first_without_orbs():
    result = format_aspects(
        [
            {"p1_name": "Sun", "p2_name": "Saturn", "aspect": "square", "orbit": 2.4},
            {"p1_name": "Moon", "p2_name": "Venus", "aspect": "conjunction", "orbit": 1.1},
            {"p1_name": "True_North_Lunar_Node", "p2_name": "Medium_Coeli", "aspect": "opposition", "orbit": -0.6},
            {"p1_name": "Pluto", "p2_name": "Sun", "aspect": "square", "orbit": -0.0},
            {"p1_name": "Mars", "p2_name": "Jupiter", "aspect": "conjunction", "orbit": -0.3},
        ],
        "NATAL ASPECTS",
    )

    assert result == [
        "NATAL ASPECTS, strongest first in each kind",
        "conjunction: Mars+Jupiter, Moon+Venus",
        "opposition: North Node/Midheaven",
        "square: Pluto/Sun, Sun/Saturn",
    ]


def test_format_transit_periods_gives_the_window_and_peak_day_without_orbs():
    result = format_transit_periods({
        "period": {"start": "2027-01-01", "end": "2027-04-30"},
        "transit_aspects": [
            {
                "transit_planet": "Saturn",
                "natal_planet": "Sun",
                "aspect_type": "square",
                "start_date": "2027-01-01",
                "end_date": "2027-04-10",
                "exact_date": "2027-02-19",
                "exact_orb": 0.0,
            },
        ],
    })

    assert result.splitlines()[-2:] == ["TRANSITS 2027-01-01 to 2027-04-30", "Saturn sq Sun: Jan1-Apr10 peak Feb19"]
