"""The built-in schedule of editable events."""

from collections.abc import Mapping
from typing import Any

from .const import ALLOW, BLOCK


def all_day_rows(_config: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """One flat event: full brightness all day with sensor on/off."""
    return [
        {
            "lights_mode": "default",
            "sensor_on": ALLOW,
            "vacancy_off": ALLOW,
            "vacancy_minutes": 0,
            "anchor": "clock",
            "time": "00:00:00",
            "name": "All Day",
            "brightness": 100,
            "brightness_change": "set",
        }
    ]


def night_rows(_config: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Night lighting: full brightness after sunset until nautical dawn shutoff."""
    active = {
        "lights_mode": "default",
        "sensor_on": ALLOW,
        "vacancy_off": ALLOW,
        "vacancy_minutes": 15,
        "brightness": 100,
        "brightness_change": "set",
    }
    return [
        active
        | {
            "anchor": "clock",
            "time": "00:00:00",
            "name": "Midnight",
        },
        {
            "lights_mode": "default",
            "sensor_on": BLOCK,
            "vacancy_off": BLOCK,
            "vacancy_minutes": None,
            "anchor": "nautical_dawn",
            "brightness": 100,
            "brightness_change": "set",
            "shutoff": True,
        },
        active
        | {
            "anchor": "sunset",
        },
    ]


def default_rows(config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the default events used by new rooms and Global Settings."""
    day = {
        "lights_mode": "default",
        "sensor_on": ALLOW,
        "vacancy_off": ALLOW,
        "vacancy_minutes": 30,
    }
    night = {
        "lights_mode": "default",
        "sensor_on": BLOCK,
        "vacancy_off": ALLOW,
        "vacancy_minutes": 2,
    }
    stay_on = {
        "lights_mode": "default",
        "sensor_on": ALLOW,
        "vacancy_off": BLOCK,
        "vacancy_minutes": None,
    }
    fade = {
        "brightness_change": "fade",
        "curve_shape": "s_curve",
        "curve_ratio": 1,
    }
    return [
        night
        | {
            "anchor": "clock",
            "time": "00:00:00",
            "name": "Midnight",
            "brightness": 1,
            "brightness_change": "set",
        },
        night
        | {
            "anchor": "nautical_dawn",
            "brightness": 1,
            "brightness_change": "set",
            "vacancy_minutes": 15,
        },
        stay_on
        | {
            "anchor": "sunrise",
            "brightness": 1,
            "brightness_change": "set",
        },
        day
        | fade
        | {
            "anchor": "clock",
            "time": "09:00:00",
            "name": "Morning",
            "brightness": 85,
        },
        day
        | fade
        | {
            "anchor": "noon",
            "name": "Solar Noon",
            "brightness": 100,
        },
        stay_on
        | fade
        | {
            "anchor": "sunset",
            "brightness": 50,
        },
        stay_on
        | {
            "anchor": "clock",
            "time": "19:00:00",
            "name": "Mid Evening",
            "brightness": 50,
            "brightness_change": "set",
        },
        stay_on
        | fade
        | {
            "anchor": "clock",
            "time": "22:00:00",
            "name": "Late Evening",
            "brightness": 10,
        },
        night
        | fade
        | {
            "anchor": "clock",
            "time": "23:00:00",
            "name": "Night",
            "brightness": 1,
            "vacancy_minutes": 15,
        },
    ]
