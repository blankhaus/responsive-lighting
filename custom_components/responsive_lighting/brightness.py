"""Map schedule brightness percentages into absolute light levels."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .const import DEFAULTS


def clamp_percent(value: int | float) -> int:
    """Keep a brightness command inside Home Assistant's percent range."""
    return max(1, min(100, round(value)))


def map_relative(percent: int | float, low: int, high: int) -> int:
    """Map a 1–100 schedule percent into an absolute brightness between low and high."""
    if high < low:
        low, high = high, low
    if high == low:
        return clamp_percent(low)
    # Keep the default 1–100 room range identical to stored event percents.
    return clamp_percent(low + (percent - 1) / 99 * (high - low))


def room_range(
    config: Mapping[str, Any], globals_: Mapping[str, Any] | None = None
) -> tuple[int, int]:
    """Resolve the room brightness range, falling back to globals then defaults."""
    shared = DEFAULTS | dict(globals_ or {})
    values = shared | dict(config)
    low = values.get("min_brightness")
    high = values.get("max_brightness")
    if low is None:
        low = shared.get("min_brightness", DEFAULTS["min_brightness"])
    if high is None:
        high = shared.get("max_brightness", DEFAULTS["max_brightness"])
    low, high = int(low), int(high)
    if high < low:
        low, high = high, low
    return low, high


def light_range(
    config: Mapping[str, Any],
    entity_id: str,
    globals_: Mapping[str, Any] | None = None,
) -> tuple[int, int]:
    """Resolve one light's brightness range within the room range."""
    low, high = room_range(config, globals_)
    bounds = (config.get("light_ranges") or {}).get(entity_id) or {}
    if bounds.get("min") is not None:
        low = int(bounds["min"])
    if bounds.get("max") is not None:
        high = int(bounds["max"])
    if high < low:
        low, high = high, low
    return low, high


def absolute_for_light(
    config: Mapping[str, Any],
    entity_id: str,
    percent: int | float,
    globals_: Mapping[str, Any] | None = None,
) -> int:
    """Convert a schedule percent into the absolute level for one light."""
    return map_relative(percent, *light_range(config, entity_id, globals_))


def relative_from_absolute(
    config: Mapping[str, Any],
    entity_id: str,
    absolute: int | float,
    globals_: Mapping[str, Any] | None = None,
) -> int:
    """Invert ``absolute_for_light`` for fixture Light controls."""
    low, high = light_range(config, entity_id, globals_)
    if high < low:
        low, high = high, low
    level = clamp_percent(absolute)
    if high == low:
        return level
    # absolute = low + (percent - 1) / 99 * (high - low)
    return clamp_percent(1 + (level - low) * 99 / (high - low))


def absolute_for_room(
    config: Mapping[str, Any],
    percent: int | float | None,
    globals_: Mapping[str, Any] | None = None,
) -> int | None:
    """Convert a schedule percent into the room's representative absolute level."""
    if percent is None:
        return None
    return map_relative(percent, *room_range(config, globals_))


def normalize_light_ranges(raw: Any) -> dict[str, dict[str, int]]:
    """Keep only explicit per-light min/max overrides."""
    if raw in (None, {}):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Invalid light ranges.")
    result: dict[str, dict[str, int]] = {}
    for entity_id, bounds in raw.items():
        if not isinstance(entity_id, str) or not entity_id.startswith("light."):
            raise ValueError(f"Invalid light: {entity_id}")
        if bounds in (None, {}):
            continue
        if not isinstance(bounds, dict):
            raise ValueError(f"Invalid range for {entity_id}.")
        cleaned: dict[str, int] = {}
        for key in ("min", "max"):
            value = bounds.get(key)
            if value is None or value == "":
                continue
            if type(value) not in (int, float) or not 1 <= float(value) <= 100:
                raise ValueError(f"Enter a brightness from 1 to 100 for {entity_id}.")
            cleaned[key] = int(value)
        if "min" in cleaned and "max" in cleaned and cleaned["min"] > cleaned["max"]:
            raise ValueError(
                "Maximum brightness must be at least the minimum brightness."
            )
        if cleaned:
            result[entity_id] = cleaned
    return result
