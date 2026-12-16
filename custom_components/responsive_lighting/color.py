"""Schedule colour and CCT helpers for Home Assistant lights."""

from __future__ import annotations

from collections.abc import Mapping
from math import isnan
from typing import Any

from homeassistant.core import State

COLOR_MODE_TEMP = "color_temp"
COLOR_MODE_HS = "hs"
COLOR_MODES = frozenset({COLOR_MODE_TEMP, COLOR_MODE_HS})

# Home Assistant's practical kelvin bounds for colour-temperature lights.
MIN_KELVIN = 1500
MAX_KELVIN = 10000
DEFAULT_KELVIN = 2700
DEFAULT_HS = (30.0, 60.0)

TEMP_MODES = frozenset({COLOR_MODE_TEMP})
HS_COMPATIBLE_MODES = frozenset(
    {COLOR_MODE_HS, "xy", "rgb", "rgbw", "rgbww"}
)


def _finite_number(value: Any) -> float | None:
    if type(value) not in (int, float):
        return None
    number = float(value)
    if isnan(number):
        return None
    return number


def normalize_color(raw: Any) -> dict[str, Any] | None:
    """Normalize one colour target, or return None when unset."""
    if raw in (None, {}, ""):
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("Invalid colour.")
    mode = raw.get("color_mode") or raw.get("mode")
    if mode in (None, "", "none", "unset"):
        return None
    if mode not in COLOR_MODES:
        raise ValueError("Choose White or Color.")
    if mode == COLOR_MODE_TEMP:
        kelvin = _finite_number(raw.get("color_temp_kelvin"))
        if kelvin is None:
            kelvin = float(DEFAULT_KELVIN)
        if not MIN_KELVIN <= kelvin <= MAX_KELVIN:
            raise ValueError(
                f"Enter a colour temperature from {MIN_KELVIN} to {MAX_KELVIN} K."
            )
        return {
            "color_mode": COLOR_MODE_TEMP,
            "color_temp_kelvin": round(kelvin),
        }
    hs = raw.get("hs_color")
    if isinstance(hs, Mapping):
        hue = _finite_number(hs.get("h", hs.get("hue")))
        saturation = _finite_number(hs.get("s", hs.get("saturation")))
    elif isinstance(hs, (list, tuple)) and len(hs) >= 2:
        hue = _finite_number(hs[0])
        saturation = _finite_number(hs[1])
    else:
        hue = _finite_number(raw.get("hs_hue"))
        saturation = _finite_number(raw.get("hs_saturation"))
    if hue is None:
        hue = DEFAULT_HS[0]
    if saturation is None:
        saturation = DEFAULT_HS[1]
    if not 0 <= hue <= 360:
        raise ValueError("Enter a hue from 0 to 360.")
    if not 0 <= saturation <= 100:
        raise ValueError("Enter a saturation from 0 to 100.")
    return {
        "color_mode": COLOR_MODE_HS,
        "hs_color": [round(hue, 3), round(saturation, 3)],
    }


def color_from_event(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """Read event-level colour fields into a normalized target."""
    mode = row.get("color_mode")
    if mode in (None, "", "none", "unset") and "color_temp_kelvin" not in row and (
        "hs_color" not in row
    ):
        return None
    payload = {
        "color_mode": mode,
        "color_temp_kelvin": row.get("color_temp_kelvin"),
        "hs_color": row.get("hs_color"),
    }
    return normalize_color(payload)


def apply_color_fields(target: dict[str, Any], color: Mapping[str, Any] | None) -> None:
    """Write normalized colour fields onto an event or policy dict."""
    for key in ("color_mode", "color_temp_kelvin", "hs_color"):
        target.pop(key, None)
    if not color:
        return
    target["color_mode"] = color["color_mode"]
    if color["color_mode"] == COLOR_MODE_TEMP:
        target["color_temp_kelvin"] = color["color_temp_kelvin"]
    else:
        target["hs_color"] = list(color["hs_color"])


def strip_event_level_color(row: dict[str, Any]) -> dict[str, Any]:
    """Drop event-wide colour fields; colour is configured per light only."""
    for key in ("color_mode", "color_temp_kelvin", "hs_color"):
        row.pop(key, None)
    return row


def chart_color_from_change(
    color: Mapping[str, Any] | None,
    light_colors: Mapping[str, Mapping[str, Any]] | None,
) -> dict[str, Any] | None:
    """Pick a representative colour for chart dots from per-light or legacy event colour."""
    if light_colors:
        for value in light_colors.values():
            cleaned = normalize_color(value)
            if cleaned:
                return cleaned
    if color:
        return dict(color)
    return None


def normalize_light_colors(raw: Any) -> dict[str, dict[str, Any]]:
    """Keep only explicit per-light colour overrides."""
    if raw in (None, {}):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Invalid light colours.")
    result: dict[str, dict[str, Any]] = {}
    for entity_id, values in raw.items():
        if not isinstance(entity_id, str) or not entity_id.startswith("light."):
            raise ValueError(f"Invalid light: {entity_id}")
        cleaned = normalize_color(values)
        if cleaned:
            result[entity_id] = cleaned
    return result


def color_service_data(state: State, color: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return light.turn_on colour kwargs supported by this entity, if any."""
    if not color:
        return {}
    modes = set(state.attributes.get("supported_color_modes") or ())
    mode = color.get("color_mode")
    if mode == COLOR_MODE_TEMP and modes & TEMP_MODES:
        kelvin = int(color["color_temp_kelvin"])
        low = state.attributes.get("min_color_temp_kelvin")
        high = state.attributes.get("max_color_temp_kelvin")
        if isinstance(low, (int, float)):
            kelvin = max(kelvin, int(low))
        if isinstance(high, (int, float)):
            kelvin = min(kelvin, int(high))
        return {"color_temp_kelvin": kelvin}
    if mode == COLOR_MODE_HS and modes & HS_COMPATIBLE_MODES:
        hue, saturation = color["hs_color"]
        return {"hs_color": [float(hue), float(saturation)]}
    return {}


def same_color_service(state: State, desired: Mapping[str, Any]) -> bool:
    """Return whether the light already reports the desired colour service data."""
    if not desired:
        return True
    if "color_temp_kelvin" in desired:
        actual = state.attributes.get("color_temp_kelvin")
        return actual is not None and int(actual) == int(desired["color_temp_kelvin"])
    if "hs_color" in desired:
        actual = state.attributes.get("hs_color")
        if not isinstance(actual, (list, tuple)) or len(actual) != 2:
            return False
        want = desired["hs_color"]
        return round(float(actual[0]), 1) == round(float(want[0]), 1) and round(
            float(actual[1]), 1
        ) == round(float(want[1]), 1)
    return True


def describe_color(color: Mapping[str, Any] | None) -> str | None:
    """Short label for editor facts and diagnostics."""
    if not color:
        return None
    if color.get("color_mode") == COLOR_MODE_TEMP:
        return f"{color['color_temp_kelvin']} K"
    if color.get("color_mode") == COLOR_MODE_HS:
        hue, saturation = color["hs_color"]
        return f"HS {hue:g}° / {saturation:g}%"
    return None
