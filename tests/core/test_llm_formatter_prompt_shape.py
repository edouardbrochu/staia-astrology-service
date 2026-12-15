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
        "aspects": {
            "transits_to_natal": [
                {"p1_name": "Mars", "p2_name": "Jupiter", "aspect": "sextile", "orbit": 0.62},
                {"p1_name": "Jupiter", "p2_name": "Mars", "aspect": "sextile", "orbit": -0.39},
            ],
        },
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

    assert "Transit / natal · closest first (* closest of kind)\n1 Jupiter sxt* Mars\n2 Mars sxt Jupiter" in result
    assert "CURRENT TRANSITS" in result
    assert "Chiron in Tau 10°" in result
    assert "Midheaven in Can 8°" in result
    assert "North Node in Aqu 15° (Rx)" in result
    assert "South Node in Leo 15° (Rx)" in result


def test_aspects_rank_across_kinds_and_mark_the_first_of_each_kind():
    result = format_aspects(
        [
            {"p1_name": "Sun", "p2_name": "Saturn", "aspect": "square", "orbit": 2.4},
            {"p1_name": "Moon", "p2_name": "Venus", "aspect": "conjunction", "orbit": 1.1},
            {"p1_name": "True_North_Lunar_Node", "p2_name": "Medium_Coeli", "aspect": "opposition", "orbit": -0.6},
            {"p1_name": "Pluto", "p2_name": "Sun", "aspect": "square", "orbit": -0.0},
            {"p1_name": "Mars", "p2_name": "Jupiter", "aspect": "conjunction", "orbit": -0.3},
        ],
        "Natal",
    )

    assert result == [
        "Natal · closest first (* closest of kind)",
        "1 Pluto sq* Sun",
        "2 Mars conj* Jupiter",
        "3 NN opp* MC",
        "4 Moon conj Venus",
        "5 Sun sq Saturn",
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
        "total_aspect_count": 1,
    })

    assert result.splitlines()[-2:] == ["TRANSITS 2027-01-01 to 2027-04-30", "Saturn sq Sun: Jan1-Apr10 peak Feb19"]


def test_format_transit_periods_says_when_weaker_transits_were_left_out():
    result = format_transit_periods({
        "period": {"start": "2026-12-11", "end": "2027-06-01"},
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
        "total_aspect_count": 134,
    })

    assert result.splitlines()[-3:] == [
        "TRANSITS 2026-12-11 to 2027-06-01",
        "Strongest 1 of 134 shown; the rest still occur (shorter range lists more).",
        "Saturn sq Sun: Jan1'27-Apr10'27 peak Feb19'27",
    ]


def test_format_transit_periods_dates_carry_the_year_unless_one_year_holds_everything():
    def line(start: str, end: str, exact: str) -> str:
        return format_transit_periods({
            "period": {"start": "2026-02-01", "end": "2026-12-31"},
            "transit_aspects": [{"transit_planet": "Venus", "natal_planet": "Mars", "aspect_type": "trine", "start_date": start, "end_date": end, "exact_date": exact, "exact_orb": 0.1}],
            "total_aspect_count": 1,
        }).splitlines()[-1]

    assert line("2026-03-02", "2026-03-12", "2026-03-07") == "Venus tri Mars: Mar2-12 peak Mar7"
    # Followed past the range, a January peak without its year could be either January.
    assert line("2027-01-25", "2027-02-05", "2027-01-30") == "Venus tri Mars: Jan25'27-Feb5'27 peak Jan30'27"
