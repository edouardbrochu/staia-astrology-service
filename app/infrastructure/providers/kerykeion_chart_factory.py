"""Centralized Kerykeion chart construction with explicit chart-system settings."""

from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kerykeion import AstrologicalSubjectFactory, EphemerisDataFactory
from kerykeion.schemas.models import AstrologicalSubjectModel

from app.config.chart_system import ChartSystemConfig
from app.domain.models import BirthData

# Points every chart tracks, so aspects to them are found. Kerykeion 6 dropped the
# south node, descendant, IC, and Mean Lilith from its defaults; keep them.
ACTIVE_POINTS = [
    "Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto",
    "True_North_Lunar_Node", "True_South_Lunar_Node", "Chiron", "Mean_Lilith",
    "Ascendant", "Medium_Coeli", "Descendant", "Imum_Coeli",
]

# Aspects and orbs Kerykeion looks for before our own per-preset orb filter.
ACTIVE_ASPECTS = [
    {"name": "conjunction", "orb": 10},
    {"name": "opposition", "orb": 10},
    {"name": "trine", "orb": 8},
    {"name": "sextile", "orb": 6},
    {"name": "square", "orb": 5},
    {"name": "quintile", "orb": 1},
]

# Charts beyond ±66° latitude are cast at ±66°, as Kerykeion 5 did, so Placidus
# houses stay defined. Kerykeion 6 would switch them to Porphyry but keep the
# Placidus label, and a composite of one polar parent would fail.
POLAR_LATITUDE_LIMIT = 66.0


class KerykeionChartFactory:
    """Create Kerykeion subjects and ephemerides with one canonical chart system."""

    def __init__(self, chart_system: ChartSystemConfig):
        self.chart_system = chart_system

    def metadata(self) -> dict[str, str | None]:
        """Return serialized chart-system metadata for responses."""
        return self.chart_system.to_metadata()

    def create_subject(self, name: str, birth_data: BirthData) -> AstrologicalSubjectModel:
        """Create a natal subject with the canonical chart-system settings."""
        date(birth_data.year, birth_data.month, birth_data.day)  # ValueError for dates like February 30
        _validate_timezone(birth_data.timezone)
        subject = AstrologicalSubjectFactory.from_birth_data(
            name=name,
            year=birth_data.year,
            month=birth_data.month,
            day=birth_data.day,
            hour=birth_data.hour,
            minute=birth_data.minute,
            lng=birth_data.longitude,
            lat=_polar_clamped(birth_data.latitude),
            tz_str=birth_data.timezone,
            is_dst=False,
            online=False,
            zodiac_type=self.chart_system.zodiac_type,
            sidereal_mode=self.chart_system.sidereal_mode,
            houses_system_identifier=self.chart_system.house_system_identifier,
            perspective_type=self.chart_system.perspective_type,
            active_points=ACTIVE_POINTS,
        )
        self._assert_chart_system(subject)
        return subject

    def create_ephemeris(
        self,
        start_datetime: datetime,
        end_datetime: datetime,
        location: BirthData,
        step_days: int,
        max_days: int,
        active_points: list[str],
    ) -> EphemerisDataFactory:
        """Create ephemeris data with the canonical chart-system settings."""
        _validate_timezone(location.timezone)
        return EphemerisDataFactory(
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            lng=location.longitude,
            lat=_polar_clamped(location.latitude),
            tz_str=location.timezone,
            is_dst=False,
            step_type="days",
            step=step_days,
            zodiac_type=self.chart_system.zodiac_type,
            sidereal_mode=self.chart_system.sidereal_mode,
            houses_system_identifier=self.chart_system.house_system_identifier,
            perspective_type=self.chart_system.perspective_type,
            max_days=max_days,
            active_points=active_points,
        )

    def _assert_chart_system(self, subject: AstrologicalSubjectModel) -> None:
        """Fail fast if a subject was built with the wrong chart system."""
        if subject.zodiac_type != self.chart_system.zodiac_type:
            raise ValueError(
                f"Unexpected zodiac_type {subject.zodiac_type!r}; expected {self.chart_system.zodiac_type!r}"
            )
        if subject.houses_system_identifier != self.chart_system.house_system_identifier:
            raise ValueError(
                "Unexpected houses_system_identifier "
                f"{subject.houses_system_identifier!r}; expected {self.chart_system.house_system_identifier!r}"
            )
        if subject.sidereal_mode != self.chart_system.sidereal_mode:
            raise ValueError(
                f"Unexpected sidereal_mode {subject.sidereal_mode!r}; expected {self.chart_system.sidereal_mode!r}"
            )
        if subject.perspective_type != self.chart_system.perspective_type:
            raise ValueError(
                f"Unexpected perspective_type {subject.perspective_type!r}; expected {self.chart_system.perspective_type!r}"
            )


def _polar_clamped(latitude: float) -> float:
    return max(-POLAR_LATITUDE_LIMIT, min(POLAR_LATITUDE_LIMIT, latitude))


def _validate_timezone(timezone_name: str | None) -> None:
    """Reject unknown timezones as invalid birth data.

    Kerykeion localizes with ``is_dst=False``, so a spring-forward gap time
    resolves to the offset before the gap (00:30 in a 00:00-to-01:00 gap is
    charted as 01:30 on the new clock) and a fall-back time uses standard time.
    """
    try:
        ZoneInfo(timezone_name or "Europe/London")
    except ZoneInfoNotFoundError as error:
        raise ValueError(f"Unknown timezone {timezone_name!r}") from error
