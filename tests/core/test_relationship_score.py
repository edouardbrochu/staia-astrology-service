"""Tests for Ciro Discepolo's couple affinity score."""

from app.core.relationship_score import discepolo_score


def _aspect(p1: str, kind: str, p2: str, orbit: float = 3.0) -> dict:
    return {"p1_name": p1, "aspect": kind, "p2_name": p2, "orbit": orbit}


def test_moon_moon_and_ascendant_ascendant_aspects_score():
    aspects = [_aspect("Moon", "trine", "Moon"), _aspect("Ascendant", "sextile", "Ascendant")]

    assert discepolo_score(aspects, same_sun_modality=False) == 8


def test_sun_sun_square_and_sun_moon_conjunction_score_more_when_tight():
    aspects = [
        _aspect("Sun", "square", "Sun", orbit=1.5),
        _aspect("Moon", "conjunction", "Sun", orbit=4.0),
    ]

    assert discepolo_score(aspects, same_sun_modality=False) == 11 + 8


def test_sun_sun_conjunction_scores_as_an_ordinary_contact():
    assert discepolo_score([_aspect("Sun", "conjunction", "Sun", orbit=1.0)], same_sun_modality=True) == 4 + 5


def test_destiny_signs_score_only_without_a_sun_sun_square_or_opposition():
    assert discepolo_score([], same_sun_modality=True) == 5
    assert discepolo_score([_aspect("Sun", "opposition", "Sun")], same_sun_modality=True) == 8


def test_venus_mars_scores_and_other_contacts_do_not():
    aspects = [
        _aspect("Mars", "trine", "Venus"),
        _aspect("Venus", "conjunction", "Venus"),
        _aspect("Sun", "trine", "Jupiter"),
        _aspect("Moon", "semi-square", "Ascendant"),
    ]

    assert discepolo_score(aspects, same_sun_modality=False) == 4
