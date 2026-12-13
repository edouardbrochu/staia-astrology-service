"""Shared chart payload builders for application services."""

from app.core.llm_formatter import filter_aspects, simplify_planets
from app.domain.models import NatalChart


def natal_chart_payload(natal_chart: NatalChart) -> dict:
    """Build the standard natal-chart payload used by profile-style responses."""
    return {
        "birth_data": natal_chart.planets.get("birth_data"),
        "planets": {k: v for k, v in natal_chart.planets.items() if k != "birth_data"},
        "houses": natal_chart.houses,
        "points": natal_chart.points,
    }


def llm_natal_chart_payload(natal_chart: NatalChart) -> dict:
    """Build the simplified natal-chart payload used by compact transit responses."""
    natal_planets = {k: v for k, v in natal_chart.planets.items() if k != "birth_data"}
    return {
        "birth_data": natal_chart.planets.get("birth_data"),
        "planets": simplify_planets(natal_planets),
        "houses": natal_chart.houses,
        "points": simplify_planets(natal_chart.points),
        "aspects": filter_aspects(natal_chart.aspects),
    }


# Chart data the app draws next to a chat tool reply. Only the ten planets and the
# five major aspects are drawn; everything else stays in the text the model reads.
CHART_PLANETS = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto")
CHART_ASPECTS = ("conjunction", "sextile", "square", "trine", "opposition")
_HOUSE_KEYS = (
    "first_house", "second_house", "third_house", "fourth_house", "fifth_house", "sixth_house",
    "seventh_house", "eighth_house", "ninth_house", "tenth_house", "eleventh_house", "twelfth_house",
)


def _degrees(value: float) -> float:
    return round(float(value), 2)


def natal_wheel_chart(natal_chart: dict, natal_aspects: list[dict]) -> dict:
    """Wheel data from a natal_chart_payload: angles, house cusps, planet longitudes and
    the major aspects between the planets (the ones the model reads)."""
    planets = natal_chart["planets"]
    points = natal_chart["points"]
    houses = natal_chart["houses"]
    return {
        "type": "natal",
        "ascendant": _degrees(points["ascendant"]["abs_pos"]),
        "midheaven": _degrees(points["medium_coeli"]["abs_pos"]),
        "house_cusps": [_degrees(houses[key]["abs_pos"]) for key in _HOUSE_KEYS],
        "planets": [{"name": name, "longitude": _degrees(planets[name]["abs_pos"])} for name in CHART_PLANETS],
        "aspects": _planet_aspects(filter_aspects(natal_aspects)),
    }


def composite_wheel_chart(composite: dict) -> dict:
    """The composite (a CompositeChart dump) drawn like a natal wheel; its type tells the
    app it is two people's chart."""
    return {**natal_wheel_chart(composite, composite["aspects"]), "type": "composite"}


def _planet_aspects(aspects: list[dict]) -> list[dict]:
    """Each major aspect between two of the ten planets, as two planets and an orb."""
    result = []
    for aspect in aspects:
        planet1 = aspect["p1_name"].lower()
        planet2 = aspect["p2_name"].lower()
        aspect_type = aspect["aspect"].lower()
        if planet1 not in CHART_PLANETS or planet2 not in CHART_PLANETS or aspect_type not in CHART_ASPECTS:
            continue
        result.append({
            "planet1": planet1,
            "aspect": aspect_type,
            "planet2": planet2,
            "orb": round(abs(float(aspect["orbit"])), 1),
        })
    return result


def transit_streaks_chart(transit_data: dict) -> dict:
    """Each transit between two of the ten planets with its active window and exact day inside the range."""
    transits = []
    for aspect in transit_data["range_aspects"]:
        transit_planet = aspect["transit_planet"].lower()
        natal_planet = aspect["natal_planet"].lower()
        aspect_type = aspect["aspect_type"].lower()
        if transit_planet not in CHART_PLANETS or natal_planet not in CHART_PLANETS or aspect_type not in CHART_ASPECTS:
            continue
        transits.append({
            "transit_planet": transit_planet,
            "aspect": aspect_type,
            "natal_planet": natal_planet,
            "start_date": aspect["start_date"],
            "end_date": aspect["end_date"],
            "exact_date": aspect["exact_date"],
            "exact_orb": aspect["exact_orb"],
        })
    period = transit_data["period"]
    return {"type": "transits", "start_date": period["start"], "end_date": period["end"], "transits": transits}


def synastry_threads_chart(synastry_data: dict, score: int | None) -> dict:
    """The compatibility score and each major aspect between one person's planet and the other's."""
    aspects = []
    for aspect in synastry_data["synastry"]["aspects"]:
        person1_planet = aspect["p1_name"].lower()
        person2_planet = aspect["p2_name"].lower()
        aspect_type = aspect["aspect"].lower()
        if person1_planet not in CHART_PLANETS or person2_planet not in CHART_PLANETS or aspect_type not in CHART_ASPECTS:
            continue
        aspects.append({
            "person1_planet": person1_planet,
            "aspect": aspect_type,
            "person2_planet": person2_planet,
            "orb": round(float(aspect["orbit"]), 1),
        })
    return {"type": "synastry", "score": score, "aspects": aspects}
