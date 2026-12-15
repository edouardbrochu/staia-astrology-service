"""Relationship application service - orchestrates synastry and composite calculations."""

import json

from app.application.chart_payloads import composite_wheel_chart, synastry_threads_chart
from app.application.unknown_birth_data_policy import (
    has_unknown_birth_data,
    prepend_note_after_chart_system,
    safe_partial_composite_result,
    synastry_caution_note,
)
from app.core.llm_formatter import format_composite_chart, format_synastry, score_to_percentage
from app.domain.models import BirthData
from app.domain.ports import IAstrologyProvider


class RelationshipService:
    """
    Application service for two-person relationship astrology.

    Calculates synastry (cross-chart aspects) and the midpoint composite chart.
    """

    def __init__(self, provider: IAstrologyProvider):
        """
        Initialize with astrology provider.

        Args:
            provider: Astrology calculation provider (injected dependency)
        """
        self.provider = provider

    def analyze_synastry(self, person1_data: BirthData, person2_data: BirthData) -> dict:
        """
        Analyze synastry between two people.

        Args:
            person1_data: First person's birth information
            person2_data: Second person's birth information

        Returns:
            Dict containing synastry aspects and relationship score
        """
        # Calculate both natal charts
        chart1 = self.provider.calculate_natal_chart(person1_data)
        chart2 = self.provider.calculate_natal_chart(person2_data)

        # Calculate synastry
        synastry = self.provider.calculate_synastry(chart1, chart2)

        # Build relationship score dict if available
        relationship_score = None
        if synastry.relationship_score:
            relationship_score = {
                "score_value": synastry.relationship_score.score_value,
                "is_destiny_sign": synastry.relationship_score.is_destiny_sign,
            }

        # Return synastry data with relationship score
        return {
            "chart_system": chart1.chart_system,
            "synastry": {
                "aspects": synastry.aspects
            },
            "relationship_score": relationship_score,
        }

    def synastry_tool_result(
        self,
        person1_data: BirthData,
        person2_data: BirthData,
        *,
        person1_label: str | None = None,
        person2_label: str | None = None,
    ) -> dict:
        """
        Analyze synastry with LLM-optimized compact output.

        Args:
            person1_data: First person's birth information
            person2_data: Second person's birth information

        Returns:
            {"text": compact text for the model, "chart": score and cross-chart aspects
            for the app}
        """
        synastry_data = self.analyze_synastry(person1_data, person2_data)
        person1_label = _synastry_label(person1_label, "Person1")
        person2_label = _synastry_label(person2_label, "Person2")
        if person1_label.casefold() == person2_label.casefold():
            person1_label, person2_label = "Person1", "Person2"
        text = format_synastry(synastry_data, person1_label, person2_label)
        affected = _affected_people(person1_data, person1_label, person2_data, person2_label)
        if affected:
            text = prepend_note_after_chart_system(text, synastry_caution_note(affected))
        relationship_score = synastry_data["relationship_score"]
        score = score_to_percentage(relationship_score["score_value"]) if relationship_score else None
        return {"text": text, "chart": synastry_threads_chart(synastry_data, score)}

    def composite_tool_result(
        self,
        person1_data: BirthData,
        person2_data: BirthData,
        *,
        person1_label: str | None = None,
        person2_label: str | None = None,
    ) -> dict:
        """
        Calculate the midpoint composite chart: compact text for the model and the
        wheel for the app.

        With unknown birth time or location for either person, only planets
        whose composite sign is certain are in the text, with a note, and the app
        gets a signs-only wheel.
        """
        affected = _affected_people(person1_data, person1_label, person2_data, person2_label)
        if affected:
            return safe_partial_composite_result(
                provider=self.provider,
                person1_data=person1_data,
                person2_data=person2_data,
                affected=affected,
            )
        chart1 = self.provider.calculate_natal_chart(person1_data)
        chart2 = self.provider.calculate_natal_chart(person2_data)
        composite = self.provider.calculate_composite(chart1, chart2)
        composite_data = composite.model_dump()
        return {"text": format_composite_chart(composite_data), "chart": composite_wheel_chart(composite_data)}


def _synastry_label(label: str | None, fallback: str) -> str:
    name = " ".join((label or "").split()) or fallback
    # Quote names containing the owner separator so both names stay recognizable.
    return json.dumps(name, ensure_ascii=False) if "/" in name else name


def _affected_people(
    person1_data: BirthData,
    person1_label: str | None,
    person2_data: BirthData,
    person2_label: str | None,
) -> list[tuple[BirthData, str | None]]:
    """People whose birth time or location is unknown, with their labels."""
    return [
        (birth_data, label)
        for birth_data, label in ((person1_data, person1_label), (person2_data, person2_label))
        if has_unknown_birth_data(birth_data)
    ]
