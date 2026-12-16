"""Solar times and settings used by the event schedule."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from .const import DEFAULTS

DAY = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class SolarTimes:
    """Actual or estimated local solar events, expressed as timestamps."""

    dawn: float
    sunrise: float
    noon: float
    sunset: float
    estimated: bool = False
    nautical_dawn: float | None = None
    golden_hour_sunrise: float | None = None
    golden_hour_sunset: float | None = None
    dusk: float | None = None
    nautical_dusk: float | None = None
    missing: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Settings:
    """The room settings shared by scheduled events."""

    night_pct: int
    noon_pct: int
    min_brightness: int
    max_brightness: int
    turn_on: str
    turn_off: str
    day_vacancy: float
    door_delay: float
    timeout: float
    manual_hold: float
    transition: float

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "Settings":
        """Load values from the room settings."""
        values = DEFAULTS | dict(config)
        low = int(values["min_brightness"])
        high = int(values["max_brightness"])
        if high < low:
            low, high = high, low
        return cls(
            night_pct=int(values["night_pct"]),
            noon_pct=int(values["noon_pct"]),
            min_brightness=low,
            max_brightness=high,
            turn_on=values["turn_on"],
            turn_off=values["turn_off"],
            day_vacancy=float(values["day_vacancy_minutes"]) * 60,
            door_delay=float(values["door_close_seconds"]),
            timeout=float(values["timeout_minutes"]) * 60,
            manual_hold=float(values["manual_hold_minutes"]) * 60,
            transition=float(values["transition_seconds"]),
        )


def _progress(now: float, begin: float, end: float) -> float:
    return min(1.0, max(0.0, (now - begin) / max(1.0, end - begin)))
