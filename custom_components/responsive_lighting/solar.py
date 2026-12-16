"""Build a room schedule from Home Assistant location and solar times."""

from datetime import UTC, date, datetime, time
from functools import lru_cache
from typing import Any

from astral import SunDirection
from astral.sun import dawn, dusk, golden_hour, noon, sunrise, sunset
from homeassistant.core import HomeAssistant
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.util import dt as dt_util

from .schedule import Settings, SolarTimes
from .timeline import TimelineSchedule


def schedule_for_room(
    hass: HomeAssistant, settings: Settings, config: dict
) -> TimelineSchedule:
    """Build the schedule using Home Assistant’s location and time zone."""
    zone = dt_util.get_time_zone(hass.config.time_zone) or UTC
    observer = get_astral_observer(hass)

    def sun_time(event, day: date, **kwargs: Any) -> float | None:
        try:
            return event(observer, day, tzinfo=zone, **kwargs).timestamp()
        except ValueError:
            return None

    def golden_hour_start(day: date, direction: SunDirection) -> float | None:
        """Return when golden hour begins for sunrise or sunset."""
        try:
            start, _end = golden_hour(observer, day, direction, tzinfo=zone)
        except ValueError:
            return None
        return start.timestamp()

    @lru_cache(maxsize=5)
    def solar(day: date) -> SolarTimes:
        # Astral resolves events against the same local date as the room.
        actual = {
            event.__name__: sun_time(event, day)
            for event in (dawn, sunrise, noon, sunset)
        }
        missing = frozenset(key for key, stamp in actual.items() if stamp is None)
        if missing:
            fallback = {
                key: datetime.combine(day, at, zone).timestamp()
                for key, at in zip(
                    actual, (time(6, 30), time(7), time(12), time(18)), strict=True
                )
            }
            actual = fallback | {
                key: stamp for key, stamp in actual.items() if stamp is not None
            }
        return SolarTimes(
            **actual,
            estimated=bool(missing),
            nautical_dawn=sun_time(dawn, day, depression=12),
            golden_hour_sunrise=golden_hour_start(day, SunDirection.RISING),
            golden_hour_sunset=golden_hour_start(day, SunDirection.SETTING),
            dusk=sun_time(dusk, day, depression=6),
            nautical_dusk=sun_time(dusk, day, depression=12),
            missing=missing,
        )

    return TimelineSchedule(settings, zone, solar, config)
