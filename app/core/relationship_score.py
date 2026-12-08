"""Ciro Discepolo's couple affinity score.

Rules from Discepolo's article "Le affinità elettive"
(http://www.cirodiscepolo.it/Articoli/Discepoloele.htm):

- Sun–Sun square or opposition: 8 points, 11 within 2°.
- Sun–Moon conjunction, either way: 8 points, 11 within 2°.
- Any other aspect between one person's Sun, Moon or Ascendant and the
  other's Sun, Moon or Ascendant: 4 points each (Moon–Moon and
  Ascendant–Ascendant included).
- Venus–Mars aspect, either way: 4 points.
- Suns in the same modality ("destiny signs"): 5 points, unless a Sun–Sun
  square or opposition already scored.

Only the five major aspects count.
"""

from collections.abc import Iterable
from typing import Any

MAJOR_ASPECTS = {"conjunction", "sextile", "square", "trine", "opposition"}
LINKED_POINTS = {"Sun", "Moon", "Ascendant"}
TIGHT_ORB = 2
TIGHT_POINTS = 11
STRONG_POINTS = 8
ASPECT_POINTS = 4
DESTINY_SIGN_POINTS = 5


def discepolo_score(aspects: Iterable[Any], same_sun_modality: bool) -> int:
    """Total points for the aspects between two charts (person 1's point first in each).

    Each aspect is read by key: `p1_name`, `p2_name`, `aspect` and `orbit`.
    """
    score = 0
    sun_sun_hard = False
    for aspect in aspects:
        kind = aspect["aspect"]
        if kind not in MAJOR_ASPECTS:
            continue
        pair = {aspect["p1_name"], aspect["p2_name"]}
        strong = STRONG_POINTS if aspect["orbit"] > TIGHT_ORB else TIGHT_POINTS
        if pair == {"Sun"} and kind in ("square", "opposition"):
            score += strong
            sun_sun_hard = True
        elif pair == {"Sun", "Moon"} and kind == "conjunction":
            score += strong
        elif pair <= LINKED_POINTS or pair == {"Venus", "Mars"}:
            score += ASPECT_POINTS
    if same_sun_modality and not sun_sun_hard:
        score += DESTINY_SIGN_POINTS
    return score
