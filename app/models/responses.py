"""Standardized API response models."""

from typing import Literal

from pydantic import BaseModel, Field


class ChartSystemResponse(BaseModel):
    """Canonical chart-system metadata for astrology responses."""

    id: str = Field(..., description="Stable chart-system identifier")
    zodiac_type: str = Field(..., description="Zodiac framework used for calculations")
    house_system: str = Field(..., description="House system label")
    house_system_identifier: str = Field(..., description="Provider-specific house system code")
    perspective_type: str = Field(..., description="Coordinate perspective used for calculations")
    provider: str = Field(..., description="Underlying astrology engine")
    sidereal_mode: str | None = Field(None, description="Sidereal mode when sidereal charts are used")


class PlacementItem(BaseModel):
    """A single planetary or point placement in the natal chart."""

    name: str = Field(..., description="Name of the celestial body (e.g., 'Sun', 'Moon')")
    sign: str = Field(..., description="Zodiac sign (e.g., 'Aries', 'Cancer')")
    house: int | None = Field(None, description="House number (1-12), None for points like Ascendant")


class PlacementsResponse(BaseModel):
    """Response model for profile placements endpoint."""

    sun: PlacementItem = Field(..., description="Sun placement")
    moon: PlacementItem = Field(..., description="Moon placement")
    ascendant: PlacementItem = Field(..., description="Ascendant (Rising sign) placement")
    planets: list[PlacementItem] = Field(
        ...,
        description="All 10 planets with their signs and houses"
    )
    chart_system: ChartSystemResponse = Field(..., description="Chart-system metadata")


# Chat tool results: the text the model reads and the chart data the app draws.
# Only the ten planets and the five major aspects appear in chart data.


class ChartPlanet(BaseModel):
    """A planet at its ecliptic longitude."""

    name: str = Field(..., description="Lowercase planet name, e.g. 'sun'")
    longitude: float = Field(..., description="Ecliptic longitude in degrees, 0-360")


class ChartNatalAspect(BaseModel):
    """A major aspect between two natal planets."""

    planet1: str
    aspect: str
    planet2: str
    orb: float


class NatalWheelChart(BaseModel):
    """Data for the natal wheel."""

    type: Literal["natal"] = "natal"
    ascendant: float = Field(..., description="Ascendant longitude in degrees")
    midheaven: float = Field(..., description="Midheaven longitude in degrees")
    house_cusps: list[float] = Field(..., min_length=12, max_length=12, description="Cusps of houses 1-12")
    planets: list[ChartPlanet]
    aspects: list[ChartNatalAspect]


class CompositeWheelChart(NatalWheelChart):
    """The composite chart drawn as a natal wheel, marked as two people's."""

    type: Literal["composite"] = "composite"


class ChartTransit(BaseModel):
    """A moving planet's aspect to a natal planet over its active window."""

    transit_planet: str
    aspect: str
    natal_planet: str
    start_date: str = Field(..., description="YYYY-MM-DD")
    end_date: str = Field(..., description="YYYY-MM-DD")
    exact_date: str = Field(..., description="YYYY-MM-DD")
    exact_orb: float


class TransitStreaksChart(BaseModel):
    """Data for the transit streaks."""

    type: Literal["transits"] = "transits"
    start_date: str = Field(..., description="YYYY-MM-DD")
    end_date: str = Field(..., description="YYYY-MM-DD")
    transits: list[ChartTransit]


class ChartSynastryAspect(BaseModel):
    """An aspect between person 1's planet and person 2's planet."""

    person1_planet: str
    aspect: str
    person2_planet: str
    orb: float


class SynastryThreadsChart(BaseModel):
    """Data for the synastry threads."""

    type: Literal["synastry"] = "synastry"
    score: int | None = Field(None, description="Compatibility percentage, 0-100")
    aspects: list[ChartSynastryAspect]


class ChartSignPlanet(BaseModel):
    """A planet's sign: one when certain, otherwise every sign it passed through in the possible birth window, in order."""

    name: str = Field(..., description="Lowercase planet name, e.g. 'moon'")
    signs: list[str] = Field(..., min_length=1, max_length=3, description="Lowercase sign names in order, e.g. ['sagittarius', 'capricorn']")


class NatalSignsChart(BaseModel):
    """Signs-only wheel for unknown birth time or place: no ascendant, houses or degrees."""

    type: Literal["natal_signs"] = "natal_signs"
    planets: list[ChartSignPlanet]


class CompositeSignsChart(BaseModel):
    """Signs-only composite wheel when either person's birth time or place is unknown."""

    type: Literal["composite_signs"] = "composite_signs"
    planets: list[ChartSignPlanet]


class LookupProfileResult(BaseModel):
    """Lookup profile text, plus the full wheel, or a signs-only one when birth time or place is unknown."""

    text: str
    chart: NatalWheelChart | NatalSignsChart = Field(..., discriminator="type")


class TransitPeriodResult(BaseModel):
    """Transit period text and its streaks."""

    text: str
    chart: TransitStreaksChart


class SynastryResult(BaseModel):
    """Synastry text and its threads."""

    text: str
    chart: SynastryThreadsChart


class CompositeResult(BaseModel):
    """Composite text, plus its wheel, or a signs-only one when a birth time or place is unknown."""

    text: str
    chart: CompositeWheelChart | CompositeSignsChart = Field(discriminator="type")
