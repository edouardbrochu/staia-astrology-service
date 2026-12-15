"""API request models using domain models for DRY compliance."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.config.chart_system import HouseSystem, Zodiac
from app.domain.models.birth_data import BirthData


class ChartSystemRequest(BaseModel):
    """The user's chosen zodiac and house system."""

    model_config = ConfigDict(extra="forbid")

    zodiac: Zodiac
    house_system: HouseSystem


class ProfileRequest(BirthData):
    """
    Request model for astrological profile (natal chart + transits).

    Inherits birth data fields from domain BirthData model.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "year": 1990,
                "month": 3,
                "day": 15,
                "hour": 14,
                "minute": 30,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "timezone": "America/New_York",
                "transit_date": "2025-10-30T12:00:00Z",
                "chart_system": {"zodiac": "western", "house_system": "placidus"}
            }
        }
    )

    # Optional transit date (defaults to current time)
    transit_date: datetime | None = Field(
        None,
        description="Date/time for transit calculation (defaults to current time)"
    )
    subject_label: str | None = Field(
        None,
        description="LLM-facing subject label for precision notes",
    )
    chart_system: ChartSystemRequest = Field(..., description="Zodiac and house system to calculate with")


class TransitPeriodRequest(BirthData):
    """
    Request model for transit period calculation (past or future).

    Inherits birth data fields from domain BirthData model.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "year": 1990,
                "month": 3,
                "day": 15,
                "hour": 14,
                "minute": 30,
                "latitude": 40.7128,
                "longitude": -74.0060,
                "timezone": "America/New_York",
                "start_date": "2026-01-01",
                "end_date": "2026-12-31",
                "chart_system": {"zodiac": "western", "house_system": "placidus"}
            }
        }
    )

    start_date: str = Field(
        ...,
        description="Start date for transit period in YYYY-MM-DD format",
        pattern=r"^\d{4}-\d{2}-\d{2}$"
    )
    end_date: str = Field(
        ...,
        description="End date for transit period in YYYY-MM-DD format",
        pattern=r"^\d{4}-\d{2}-\d{2}$"
    )
    subject_label: str | None = Field(
        None,
        description="LLM-facing subject label for precision notes",
    )
    chart_system: ChartSystemRequest = Field(..., description="Zodiac and house system to calculate with")


class RelationshipRequest(BaseModel):
    """Request model for two-person relationship calculations (synastry and composite)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "person1": {
                    "year": 1990,
                    "month": 3,
                    "day": 15,
                    "hour": 14,
                    "minute": 30,
                    "latitude": 40.7128,
                    "longitude": -74.0060,
                    "timezone": "America/New_York"
                },
                "person2": {
                    "year": 1992,
                    "month": 7,
                    "day": 22,
                    "hour": 8,
                    "minute": 15,
                    "latitude": 34.0522,
                    "longitude": -118.2437,
                    "timezone": "America/Los_Angeles"
                },
                "chart_system": {"zodiac": "western", "house_system": "placidus"}
            }
        }
    )

    person1: BirthData = Field(..., description="Birth data for first person")
    person2: BirthData = Field(..., description="Birth data for second person")
    person1_label: str | None = Field(
        None,
        description="LLM-facing label for first person in synastry and precision notes",
    )
    person2_label: str | None = Field(
        None,
        description="LLM-facing label for second person in synastry and precision notes",
    )
    chart_system: ChartSystemRequest = Field(..., description="Zodiac and house system to calculate with")
