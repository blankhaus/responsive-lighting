"""Room sensor list, state labels, and occupancy flags."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .const import DOOR_SENSOR_CLASSES
from .sensor_mode import _class_token, configured_sensor, is_door_sensor

UNUSABLE_STATES = frozenset({STATE_UNKNOWN, STATE_UNAVAILABLE, "", None})
BINARY_STATES = (STATE_ON, STATE_OFF)


def sensor_entries(config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return normalized sensor rows from the list or a legacy single sensor."""
    rows = config.get("sensors")
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(rows, list):
        for row in rows:
            entry = normalize_sensor_entry(row)
            if entry is None or entry["entity_id"] in seen:
                continue
            seen.add(entry["entity_id"])
            entries.append(entry)
    if entries:
        return entries
    if sensor := configured_sensor(config):
        return [
            {
                "entity_id": sensor,
                "active_state": STATE_ON,
                "on_seconds": 0.0,
                "off_seconds": 0.0,
            }
        ]
    return []


def normalize_sensor_entry(row: Any) -> dict[str, Any] | None:
    """Return one sensor row, or None when the entity is missing."""
    if isinstance(row, str) and row:
        row = {"entity_id": row}
    if not isinstance(row, Mapping):
        return None
    entity_id = row.get("entity_id") or row.get("sensor")
    if not isinstance(entity_id, str) or "." not in entity_id:
        return None
    active = row.get("active_state", STATE_ON)
    if active not in BINARY_STATES:
        active = STATE_ON
    return {
        "entity_id": entity_id,
        "active_state": active,
        "on_seconds": _seconds(row.get("on_seconds"), 0.0),
        "off_seconds": _seconds(row.get("off_seconds"), 0.0),
    }


def _seconds(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number >= 0 else default


def device_class(hass: HomeAssistant | None, entity_id: str) -> str | None:
    """Return the binary sensor device class when Home Assistant knows it."""
    if hass is None:
        return None
    state = hass.states.get(entity_id)
    if state is not None and (
        token := _class_token(state.attributes.get("device_class"))
    ):
        return token
    return None


def state_choices(
    hass: HomeAssistant | None, entity_id: str
) -> list[dict[str, str]]:
    """Return the states this sensor can report, with labels for the editor."""
    kind = device_class(hass, entity_id)
    if kind in DOOR_SENSOR_CLASSES or is_door_sensor(hass, entity_id):
        labels = {STATE_ON: "Open", STATE_OFF: "Closed"}
    elif kind in {"motion", "occupancy", "presence", "moving"}:
        labels = {STATE_ON: "Detected", STATE_OFF: "Clear"}
    else:
        labels = {STATE_ON: "On", STATE_OFF: "Off"}
    return [{"value": state, "label": labels[state]} for state in BINARY_STATES]


def default_active_state(
    hass: HomeAssistant | None,
    entity_id: str,
    entries: list[dict[str, Any]],
) -> str:
    """Pick the usual active state for a newly added trigger."""
    return STATE_ON


def _closed_door_hold(hass: HomeAssistant | None, entry: dict[str, Any]) -> bool:
    return (
        is_door_sensor(hass, entry["entity_id"])
        and entry["active_state"] == STATE_OFF
    )


def hold_sensor_ids(
    hass: HomeAssistant | None, entries: list[dict[str, Any]]
) -> set[str]:
    """A closed door holds only when another trigger can start the visit."""
    holds = {
        entry["entity_id"]
        for entry in entries
        if _closed_door_hold(hass, entry)
    }
    starters = {
        entry["entity_id"]
        for entry in entries
        if entry["entity_id"] not in holds
    }
    if not starters:
        return set()
    return holds


def occupancy_sensor_ids(
    hass: HomeAssistant | None, entries: list[dict[str, Any]]
) -> set[str]:
    """Sensors that can start a visit and turn the lights on."""
    holds = hold_sensor_ids(hass, entries)
    return {entry["entity_id"] for entry in entries if entry["entity_id"] not in holds}


def sensor_flag(
    state: str | None,
    changed_at: float | None,
    now: float,
    *,
    active_state: str,
    on_seconds: float,
    off_seconds: float,
    visit_required: bool,
    visit_active: bool,
) -> tuple[bool | None, float | None]:
    """Return whether the flag is up and when it may change.

    ``None`` means the sensor is unknown or unavailable and is left out.
    """
    if state in UNUSABLE_STATES or changed_at is None:
        return None, None
    if visit_required and not visit_active:
        return False, None
    if state == active_state:
        rise_at = changed_at + on_seconds
        if now >= rise_at:
            return True, None
        return False, rise_at
    drop_at = changed_at + off_seconds
    if now < drop_at:
        return True, drop_at
    return False, None


def evaluate_room_flags(
    entries: list[dict[str, Any]],
    readings: Mapping[str, tuple[str | None, float | None]],
    now: float,
    *,
    visit_active: bool,
    hold_ids: set[str],
) -> dict[str, Any]:
    """Combine sensor flags into one room occupancy result."""
    occupancy_up = False
    for entry in entries:
        if entry["entity_id"] in hold_ids:
            continue
        up, _change = _entry_flag(
            entry,
            readings,
            now,
            visit_active=True,
            hold=False,
        )
        if up:
            occupancy_up = True
            break
    if occupancy_up:
        visit_active = True

    flags: dict[str, bool] = {}
    next_change: float | None = None
    available = 0
    counting = False
    cleared_at: float | None = None
    for entry in entries:
        entity_id = entry["entity_id"]
        hold = entity_id in hold_ids
        up, change_at = _entry_flag(
            entry,
            readings,
            now,
            visit_active=visit_active,
            hold=hold,
        )
        if up is None:
            continue
        available += 1
        flags[entity_id] = up
        if change_at is not None and (next_change is None or change_at < next_change):
            next_change = change_at
        state = readings[entity_id][0]
        if (
            not up
            and state == entry["active_state"]
            and not (hold and not visit_active)
        ):
            counting = True
        if not up:
            drop_at = _drop_time(entry, readings, hold=hold, visit_active=visit_active)
            if drop_at is not None and (cleared_at is None or drop_at > cleared_at):
                cleared_at = drop_at
    if visit_active and flags and not any(flags.values()):
        visit_active = False
    occupied = any(flags.values())
    clear_at: float | None
    if available == 0 or occupied or counting:
        clear_at = None
    else:
        clear_at = now if cleared_at is None else cleared_at
    return {
        "visit_active": visit_active,
        "flags": flags,
        "available": available,
        "occupied": occupied,
        "next_change": next_change,
        "clear_at": clear_at,
    }


def _drop_time(
    entry: dict[str, Any],
    readings: Mapping[str, tuple[str | None, float | None]],
    *,
    hold: bool,
    visit_active: bool,
) -> float | None:
    state, changed_at = readings[entry["entity_id"]]
    if hold and not visit_active and state == entry["active_state"]:
        return None
    if state == entry["active_state"]:
        return None
    return changed_at + entry["off_seconds"]


def _entry_flag(
    entry: dict[str, Any],
    readings: Mapping[str, tuple[str | None, float | None]],
    now: float,
    *,
    visit_active: bool,
    hold: bool,
) -> tuple[bool | None, float | None]:
    state, changed_at = readings.get(entry["entity_id"], (None, None))
    return sensor_flag(
        state,
        changed_at,
        now,
        active_state=entry["active_state"],
        on_seconds=entry["on_seconds"],
        off_seconds=entry["off_seconds"],
        visit_required=hold,
        visit_active=visit_active,
    )
