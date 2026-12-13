"""Kerykeion astrology provider implementation."""

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from kerykeion import (
    AspectsFactory,
    CompositeSubjectFactory,
    TransitsTimeRangeFactory,
)
from kerykeion.ephemeris_backend import ephe, ephemeris_session
from kerykeion.settings.config_constants import DISCEPOLO_SCORE_ACTIVE_ASPECTS
from kerykeion.utilities.core import localize_naive_with_longitude_lmt, safe_timezone, utc_to_local_with_longitude_lmt

from app.config.astrology_presets import AstrologyConfig
from app.config.chart_system import ChartSystemConfig
from app.core.exceptions import ChartCalculationException, InvalidBirthDataException
from app.core.extractors import extract_celestial_objects, filter_aspects_by_orb, filter_personal_synastry_aspects
from app.core.nakshatra import nakshatra_label
from app.core.relationship_score import MAJOR_ASPECTS, discepolo_score
from app.core.temporal import normalize_transit_for_chart_timezone
from app.domain.models import (
    EPHEMERIS_FIRST_DATE,
    EPHEMERIS_LAST_DATE,
    BirthData,
    CompositeChart,
    NatalChart,
    RelationshipScore,
    Synastry,
    Transit,
    TransitAspect,
    TransitPeriodResult,
)
from app.domain.ports import IAstrologyProvider
from app.infrastructure.providers.kerykeion_chart_factory import ACTIVE_ASPECTS, KerykeionChartFactory

# Kerykeion's orbs for Discepolo's score (Discepolo states no orbs), major aspects only
DISCEPOLO_ASPECTS = [aspect for aspect in DISCEPOLO_SCORE_ACTIVE_ASPECTS if aspect["name"] in MAJOR_ASPECTS]
SCORED_POINTS = ["Sun", "Moon", "Ascendant", "Venus", "Mars"]

# Planets to track for transit periods (skip Moon - too fast, creates noise)
TRANSIT_PLANETS = ['Sun', 'Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto']

# Outer planets (generational - transits between these are not personal)
OUTER_PLANETS = {'Uranus', 'Neptune', 'Pluto'}

# Aspects to track with their orbs
TRANSIT_ASPECTS = [
    {'name': 'conjunction', 'orb': 8},
    {'name': 'opposition', 'orb': 8},
    {'name': 'square', 'orb': 6},
    {'name': 'trine', 'orb': 6},
    {'name': 'sextile', 'orb': 4},
]
TRANSIT_ORBS = {aspect['name']: aspect['orb'] for aspect in TRANSIT_ASPECTS}

ASPECT_ANGLES = {'conjunction': 0, 'sextile': 60, 'square': 90, 'trine': 120, 'opposition': 180}

# Most a planet moves between two daily samples, in degrees, rounded up from
# 1850-2149 (Mercury 2.20, Venus 1.26, Sun 1.02, Mars 0.79, Pluto 0.041)
MAX_DAILY_MOTION = {
    'Sun': 1.03, 'Mercury': 2.25, 'Venus': 1.3, 'Mars': 0.8, 'Jupiter': 0.25,
    'Saturn': 0.14, 'Uranus': 0.07, 'Neptune': 0.045, 'Pluto': 0.045,
}

# Filtering thresholds
MAX_EXACT_ORB = 3.0  # Only include aspects that get within 3° of exact
MAX_DURATION_RATIO = 0.8  # Skip aspects active >80% of the period (background noise)
BACKGROUND_MIN_PERIOD_DAYS = 30  # Only periods this long have background to skip: in a day or a week, a transit active the whole time is the main event
TARGET_CHAR_LIMIT = 3000  # Target output size
CHARS_PER_ASPECT = 50  # Average chars per aspect line
MAX_ASPECTS = TARGET_CHAR_LIMIT // CHARS_PER_ASPECT  # ~60 aspects

# Relevance weights for scoring
TRANSIT_PLANET_WEIGHT = {
    'Pluto': 10, 'Neptune': 9, 'Uranus': 8, 'Saturn': 7, 'Jupiter': 6,
    'Mars': 4, 'Sun': 2, 'Venus': 2, 'Mercury': 1
}
NATAL_PLANET_WEIGHT = {
    'Sun': 10, 'Moon': 10, 'Ascendant': 10, 'Medium_Coeli': 8,
    'Mars': 7, 'Venus': 7, 'Mercury': 5,
    'Jupiter': 4, 'Saturn': 4,
    'Uranus': 2, 'Neptune': 2, 'Pluto': 2, 'Chiron': 1
}
ASPECT_WEIGHT = {
    'conjunction': 10, 'opposition': 9, 'square': 8, 'trine': 5, 'sextile': 4
}


class KerykeionProvider(IAstrologyProvider):
    """
    Kerykeion-based implementation of the astrology provider port.

    This adapter isolates all Kerykeion-specific code, allowing easy
    substitution with other astrology libraries (Swiss Ephemeris, AstroAPI, etc.)
    """

    def __init__(self, config: AstrologyConfig, chart_system: ChartSystemConfig):
        """
        Initialize the Kerykeion provider with configuration.

        Args:
            config: Astrology configuration (planets, houses, orbs, etc.)
        """
        self.config = config
        self.chart_factory = KerykeionChartFactory(chart_system=chart_system)

    def _bodies(self, subject, names: list[str]) -> dict:
        """Extract planets or points, tagging each with its nakshatra in sidereal charts."""
        bodies = extract_celestial_objects(subject, names)
        if self.chart_factory.chart_system.zodiac_type == "Sidereal":
            for body in bodies.values():
                body["nakshatra"] = nakshatra_label(body["abs_pos"])
        return bodies

    def calculate_natal_chart(self, birth_data: BirthData) -> NatalChart:
        """
        Calculate a natal chart using Kerykeion.

        Args:
            birth_data: Birth information

        Returns:
            NatalChart domain model

        Raises:
            InvalidBirthDataException: If birth data is invalid
            ChartCalculationException: If calculation fails
        """
        try:
            # Create Kerykeion astrological subject
            subject = self.chart_factory.create_subject(name="Subject", birth_data=birth_data)

            # Calculate aspects
            aspects_result = AspectsFactory.single_chart_aspects(subject, active_aspects=ACTIVE_ASPECTS)

            # Extract data using DRY utilities
            planets = self._bodies(subject, self.config.planets)
            points = self._bodies(subject, self.config.points)
            houses = extract_celestial_objects(subject, self.config.houses)
            aspects = filter_aspects_by_orb(aspects_result, self.config.natal_orb)

            # Add birth metadata
            birth_metadata = {
                "name": subject.name,
                "date": subject.iso_formatted_local_datetime,
                "location": {
                    "city": subject.city if hasattr(subject, 'city') else None,
                    "nation": subject.nation if hasattr(subject, 'nation') else None,
                    "lat": subject.lat,
                    "lng": subject.lng,
                    "timezone": subject.tz_str
                },
                "lunar_phase": subject.lunar_phase.model_dump() if hasattr(subject, 'lunar_phase') else None
            }

            # Build domain model
            natal_chart = NatalChart(
                birth_data=birth_data,
                chart_system=self.chart_factory.metadata(),
                planets={**planets, "birth_data": birth_metadata},
                houses=houses,
                points=points,
                aspects=aspects,
                provider_data=subject  # Keep Kerykeion subject for synastry
            )

            return natal_chart

        except ValueError as e:
            raise InvalidBirthDataException(f"Invalid birth data: {str(e)}")
        except Exception as e:
            raise ChartCalculationException(f"Failed to calculate chart: {str(e)}")

    def calculate_synastry(self, chart1: NatalChart, chart2: NatalChart) -> Synastry:
        """
        Calculate synastry aspects using Kerykeion.

        Args:
            chart1: First person's natal chart
            chart2: Second person's natal chart

        Returns:
            Synastry domain model

        Raises:
            ChartCalculationException: If synastry calculation fails
        """
        try:
            # Extract Kerykeion subjects from provider data
            subject1 = chart1.provider_data
            subject2 = chart2.provider_data

            if not subject1 or not subject2:
                raise ChartCalculationException("Charts missing provider data for synastry calculation")

            # Calculate dual chart aspects
            aspects_result = AspectsFactory.dual_chart_aspects(subject1, subject2, active_aspects=ACTIVE_ASPECTS)

            # Filter aspects by orb
            aspects = filter_aspects_by_orb(aspects_result, self.config.synastry_orb)

            # Filter to personally relevant aspects (remove generational outer-to-outer)
            aspects = filter_personal_synastry_aspects(aspects)

            # Relationship score by Ciro Discepolo's own rules
            score_aspects = AspectsFactory.dual_chart_aspects(
                subject1,
                subject2,
                active_points=SCORED_POINTS,
                active_aspects=DISCEPOLO_ASPECTS,
                first_subject_is_fixed=True,
                second_subject_is_fixed=True,
            ).aspects
            same_sun_modality = subject1.sun["quality"] == subject2.sun["quality"]
            relationship_score = RelationshipScore(
                score_value=discepolo_score(score_aspects, same_sun_modality),
                is_destiny_sign=same_sun_modality,
            )

            # Build domain model
            synastry = Synastry(
                chart1=chart1,
                chart2=chart2,
                aspects=aspects,
                relationship_score=relationship_score,
            )

            return synastry

        except Exception as e:
            raise ChartCalculationException(f"Failed to calculate synastry: {str(e)}")

    def calculate_composite(self, chart1: NatalChart, chart2: NatalChart) -> CompositeChart:
        """
        Calculate the midpoint composite chart using Kerykeion.

        Each planet, point, and house cusp is the midpoint of the two natal
        positions; aspects are calculated within the composite chart.

        Raises:
            ChartCalculationException: If composite calculation fails
        """
        try:
            subject1 = chart1.provider_data
            subject2 = chart2.provider_data

            if not subject1 or not subject2:
                raise ChartCalculationException("Charts missing provider data for composite calculation")

            composite = CompositeSubjectFactory(subject1, subject2).get_midpoint_composite_subject_model()
            aspects_result = AspectsFactory.single_chart_aspects(composite, active_aspects=ACTIVE_ASPECTS)

            return CompositeChart(
                chart_system=self.chart_factory.metadata(),
                planets=self._bodies(composite, self.config.planets),
                points=self._bodies(composite, self.config.points),
                houses=extract_celestial_objects(composite, self.config.houses),
                aspects=filter_aspects_by_orb(aspects_result, self.config.natal_orb),
            )

        except Exception as e:
            raise ChartCalculationException(f"Failed to calculate composite: {str(e)}")

    def calculate_transits(
        self,
        natal_chart: NatalChart,
        transit_date: datetime,
    ) -> Transit:
        """
        Calculate transits using Kerykeion.

        Args:
            natal_chart: The natal chart to calculate transits for
            transit_date: Date/time for transit calculation

        Returns:
            Transit domain model

        Raises:
            ChartCalculationException: If transit calculation fails
        """
        try:
            # Create transit subject for the given date
            birth_data = natal_chart.birth_data
            transit_local = normalize_transit_for_chart_timezone(
                transit_date=transit_date,
                chart_timezone=birth_data.timezone,
            )
            transit_subject = self.chart_factory.create_subject(
                name="Transit",
                birth_data=BirthData(
                    year=transit_local.year,
                    month=transit_local.month,
                    day=transit_local.day,
                    hour=transit_local.hour,
                    minute=transit_local.minute,
                    latitude=birth_data.latitude,
                    longitude=birth_data.longitude,
                    timezone=birth_data.timezone,
                ),
            )

            # Extract transit planets
            transit_planets = self._bodies(transit_subject, self.config.planets)
            transit_points = self._bodies(transit_subject, self.config.points)

            # Calculate transit-to-natal aspects
            natal_subject = natal_chart.provider_data
            if natal_subject:
                aspects_result = AspectsFactory.dual_chart_aspects(transit_subject, natal_subject, active_aspects=ACTIVE_ASPECTS)
                transit_to_natal_aspects = filter_aspects_by_orb(aspects_result, self.config.transit_orb)
            else:
                transit_to_natal_aspects = []

            # Calculate current sky aspects (transiting planets to each other)
            sky_aspects_result = AspectsFactory.single_chart_aspects(transit_subject, active_aspects=ACTIVE_ASPECTS)
            current_sky_aspects = filter_aspects_by_orb(sky_aspects_result, self.config.transit_orb)

            # Build domain model
            transit = Transit(
                date=transit_local,
                planets=transit_planets,
                points=transit_points,
                aspects_to_natal=transit_to_natal_aspects,
                current_sky_aspects=current_sky_aspects
            )

            return transit

        except Exception as e:
            raise ChartCalculationException(f"Failed to calculate transits: {str(e)}")

    def calculate_transit_periods(
        self,
        natal_chart: NatalChart,
        start_date: date,
        end_date: date,
    ) -> TransitPeriodResult:
        """
        Calculate transit periods with precise timing using Kerykeion's TransitsTimeRangeFactory.

        Args:
            natal_chart: The natal chart to calculate transits for
            start_date: Start date of the period
            end_date: End date of the period

        Returns:
            TransitPeriodResult with list of TransitAspects

        Raises:
            ChartCalculationException: If calculation fails
        """
        try:
            birth_data = natal_chart.birth_data
            natal_subject = natal_chart.provider_data

            if not natal_subject:
                raise ChartCalculationException("Natal chart missing provider data")

            # Sample each day at local noon in the chart's timezone (naive datetimes are local)
            start_dt = datetime(start_date.year, start_date.month, start_date.day, 12, 0)
            end_dt = datetime(end_date.year, end_date.month, end_date.day, 12, 0)

            # Determine step size based on period length
            # Daily for short periods, weekly/monthly for longer
            total_days = (end_date - start_date).days
            if total_days <= 365:
                step_days = 1  # Daily for up to 1 year
            elif total_days <= 365 * 5:
                step_days = 7  # Weekly for 1-5 years
            else:
                step_days = 30  # Monthly for 5+ years

            # Generate ephemeris data
            ephemeris = self.chart_factory.create_ephemeris(
                start_datetime=start_dt,
                end_datetime=end_dt,
                location=birth_data,
                step_days=step_days,
                max_days=15000,
                active_points=TRANSIT_PLANETS,
            )

            ephemeris_points = ephemeris.get_ephemeris_data_as_astrological_subjects()

            # Use TransitsTimeRangeFactory to get all aspects
            transits_factory = TransitsTimeRangeFactory(
                natal_chart=natal_subject,
                ephemeris_data_points=ephemeris_points,
                active_points=TRANSIT_PLANETS,
                active_aspects=TRANSIT_ASPECTS,
            )

            result = transits_factory.get_transit_moments()

            # Post-process to extract periods with exact dates
            # Kerykeion reports each sample in UTC; its day is the local day it was sampled on
            local_days = {
                point.iso_formatted_utc_datetime: date.fromisoformat(point.iso_formatted_local_datetime[:10])
                for point in ephemeris_points
            }
            aspects, total_aspects = self._extract_transit_periods(result.transits, start_date, end_date, local_days)
            sampled_days = sorted(day for day in local_days.values() if start_date <= day <= end_date)
            followed = self._follow_past_range(aspects, natal_subject, birth_data, sampled_days[0], sampled_days[-1]) if sampled_days else aspects

            return TransitPeriodResult(
                start_date=start_date,
                end_date=end_date,
                aspects=aspects,
                followed_aspects=followed,
                total_aspects=total_aspects,
            )

        except Exception as e:
            raise ChartCalculationException(f"Failed to calculate transit periods: {str(e)}")

    def _extract_transit_periods(
        self,
        transits: list,
        start_date: date,
        end_date: date,
        local_days: dict[str, date],
    ) -> tuple[list[TransitAspect], int]:
        """
        Extract transit periods from raw Kerykeion transit data.

        Groups daily aspect data into continuous periods and finds exact dates.
        A transit that comes back later (the Sun squares a planet in May and again
        in November) is a separate period each time.
        Applies relevance scoring to limit output to ~3K chars regardless of period length.
        Returns the strongest transits and how many were found before the limit.
        """
        total_days = (end_date - start_date).days + 1

        # Track aspects across time: key -> list of (date, orb) tuples
        aspect_timeline: dict[str, list[tuple[date, float]]] = defaultdict(list)

        for transit in transits:
            transit_date = local_days[transit.date]
            if not start_date <= transit_date <= end_date:
                continue  # a local day the timezone skipped (Samoa's 2011-12-30) lands outside the range

            for asp in transit.aspects:
                transit_planet = asp.p1_name
                natal_planet = asp.p2_name

                # Skip outer-to-outer transits (generational, not personal)
                if transit_planet in OUTER_PLANETS and natal_planet in OUTER_PLANETS:
                    continue

                key = f"{transit_planet}|{asp.aspect}|{natal_planet}"
                aspect_timeline[key].append((transit_date, abs(asp.orbit)))

        # Convert timeline to TransitAspect objects with scoring
        scored_aspects: list[tuple[float, TransitAspect]] = []

        # A pass ends when a sample is missed; counted in samples, so a day the timezone skipped doesn't split one
        sample_index = {day: index for index, day in enumerate(sorted(set(local_days.values())))}
        passes: list[tuple[str, list[tuple[date, float]]]] = []
        for key, timeline in aspect_timeline.items():
            timeline.sort(key=lambda x: x[0])
            run = [timeline[0]]
            for entry in timeline[1:]:
                if sample_index[entry[0]] - sample_index[run[-1][0]] > 1:
                    passes.append((key, run))
                    run = []
                run.append(entry)
            passes.append((key, run))

        for key, timeline in passes:
            parts = key.split('|')
            transit_planet = parts[0]
            aspect_type = parts[1]
            natal_planet = parts[2]

            # Find exact date (minimum orb)
            min_orb_entry = min(timeline, key=lambda x: x[1])
            exact_date = min_orb_entry[0]
            exact_orb = min_orb_entry[1]

            # Filter: skip if never gets close to exact
            if exact_orb > MAX_EXACT_ORB:
                continue

            period_start = timeline[0][0]
            period_end = timeline[-1][0]
            duration_days = (period_end - period_start).days + 1

            # Filter: skip if active for too much of a long period (background noise)
            if total_days >= BACKGROUND_MIN_PERIOD_DAYS and duration_days / total_days > MAX_DURATION_RATIO:
                continue

            # Calculate relevance score
            score = self._calculate_relevance_score(
                transit_planet, natal_planet, aspect_type, exact_orb
            )

            aspect = TransitAspect(
                transit_planet=transit_planet,
                natal_planet=natal_planet,
                aspect_type=aspect_type,
                start_date=period_start,
                end_date=period_end,
                exact_date=exact_date,
                exact_orb=round(exact_orb, 2)
            )
            scored_aspects.append((score, aspect))

        # Sort by score (highest first), then take top N
        scored_aspects.sort(key=lambda x: x[0], reverse=True)
        top_aspects = [asp for _, asp in scored_aspects[:MAX_ASPECTS]]

        # Re-sort by exact date for chronological output
        top_aspects.sort(key=lambda x: x.exact_date)

        return top_aspects, len(scored_aspects)

    def _follow_past_range(
        self,
        aspects: list[TransitAspect],
        natal_subject,
        birth_data: BirthData,
        first_day: date,
        last_day: date,
    ) -> list[TransitAspect]:
        """
        Give a transit still in orb on the range's first or last sampled day its real start, end and peak.

        Without this a transit still building on the last day reported that day as its
        peak, and the model read the range's edge as the day it hits.
        Only the one planet's position is looked up for each day past the range, not a
        whole chart, so following every edge transit costs a few milliseconds.
        Days past the range are checked one by one, even when the range is sampled weekly
        or monthly, so the dates are exact to the day.
        """
        chart_system = self.chart_factory.chart_system
        with ephemeris_session(
            zodiac_type=chart_system.zodiac_type,
            sidereal_mode=chart_system.sidereal_mode,
            perspective_type=chart_system.perspective_type,
        ) as session_flag:
            position_flag = session_flag & ~ephe.FLG_SPEED  # speed makes each lookup ~8x slower and isn't needed
            followed = [
                self._follow_aspect(aspect, natal_subject, birth_data, position_flag, first_day, last_day)
                if aspect.start_date == first_day or aspect.end_date == last_day
                else aspect
                for aspect in aspects
            ]
        followed.sort(key=lambda x: x.exact_date)
        return followed

    @staticmethod
    def _follow_aspect(
        aspect: TransitAspect,
        natal_subject,
        birth_data: BirthData,
        position_flag: int,
        first_day: date,
        last_day: date,
    ) -> TransitAspect:
        """Follow one transit past whichever edge of the range it touches."""
        planet_id = getattr(ephe, aspect.transit_planet.upper())
        natal_position = getattr(natal_subject, aspect.natal_planet.lower()).abs_pos
        angle = ASPECT_ANGLES[aspect.aspect_type]
        chart_zone = safe_timezone(birth_data.timezone)

        def local_noon(day: date) -> datetime:
            # The moment Kerykeion samples for a day inside the range
            return localize_naive_with_longitude_lmt(
                datetime(day.year, day.month, day.day, 12), chart_zone, longitude=birth_data.longitude, is_dst=False,
            ).astimezone(UTC)

        def sampled_day(day: date) -> date:
            # A day the timezone skipped (Samoa's 2011-12-30) samples the next day's noon
            return utc_to_local_with_longitude_lmt(local_noon(day), chart_zone, longitude=birth_data.longitude).date()

        def orb(day: date) -> float:
            noon = local_noon(day)
            julian_day = ephe.julday(noon.year, noon.month, noon.day, noon.hour + noon.minute / 60 + noon.second / 3600)
            position = ephe.calc_ut(julian_day, planet_id, position_flag)[0][0]
            return abs(abs((position - natal_position + 180) % 360 - 180) - angle)

        start, end = aspect.start_date, aspect.end_date
        peak, peak_orb = aspect.exact_date, orb(aspect.exact_date)
        walk = {"orb": orb, "local_noon": local_noon, "max_orb": TRANSIT_ORBS[aspect.aspect_type], "daily_motion": MAX_DAILY_MOTION[aspect.transit_planet]}
        if start == first_day:
            start, peak, peak_orb = KerykeionProvider._walk_until_out_of_orb(edge=first_day, direction=-1, peak=peak, peak_orb=peak_orb, **walk)
        if end == last_day:
            end, peak, peak_orb = KerykeionProvider._walk_until_out_of_orb(edge=last_day, direction=1, peak=peak, peak_orb=peak_orb, **walk)
        return aspect.model_copy(update={
            "start_date": sampled_day(start), "end_date": sampled_day(end), "exact_date": sampled_day(peak), "exact_orb": round(peak_orb, 2),
        })

    @staticmethod
    def _walk_until_out_of_orb(orb, local_noon, edge: date, direction: int, max_orb: float, daily_motion: float, peak: date, peak_orb: float):
        """
        Step from the edge until the transit leaves orb; return the last day in orb and the tightest day.

        Every transit ends (a slow Pluto one can last 15 years), so the walk stops only
        there or at the end of the ephemeris. The orb changes by at most daily_motion
        every 24 hours, so days that can neither leave orb nor beat the tightest day are
        skipped: the result is the same as checking every day, with far fewer lookups.
        The skip is measured in hours between local noons, which clock changes stretch.
        """
        last_allowed = EPHEMERIS_FIRST_DATE if direction < 0 else EPHEMERIS_LAST_DATE
        day, day_orb = edge, orb(edge)
        while (remaining := abs((last_allowed - day).days)) > 0:
            safe_time = timedelta(days=min(max_orb - day_orb, day_orb - peak_orb) / daily_motion)
            steps = max(1, min(safe_time.days, remaining))
            while steps > 1 and abs(local_noon(day + timedelta(days=direction * steps)) - local_noon(day)) > safe_time:
                steps -= 1
            next_day = day + timedelta(days=direction * steps)
            next_orb = orb(next_day)
            if next_orb > max_orb:
                break
            day, day_orb = next_day, next_orb
            if day_orb < peak_orb:
                peak, peak_orb = day, day_orb
        return day, peak, peak_orb

    @staticmethod
    def _calculate_relevance_score(
        transit_planet: str,
        natal_planet: str,
        aspect_type: str,
        exact_orb: float
    ) -> float:
        """
        Calculate relevance score for an aspect.

        Higher score = more astrologically significant.
        Score = transit_weight × natal_weight × aspect_weight × orb_weight
        """
        transit_w = TRANSIT_PLANET_WEIGHT.get(transit_planet, 1)
        natal_w = NATAL_PLANET_WEIGHT.get(natal_planet, 1)
        aspect_w = ASPECT_WEIGHT.get(aspect_type.lower(), 1)

        # Orb weight: tighter orb = higher score (0° = 10, 3° = 1)
        orb_w = max(1, 10 - (exact_orb * 3))

        return transit_w * natal_w * aspect_w * orb_w
