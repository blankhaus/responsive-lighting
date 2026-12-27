"""Classify the room binary sensor as occupancy or door contact."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (
    DOOR,
    DOOR_CLOSED,
    DOOR_SENSOR_CLASSES,
    MANUAL,
    OCCUPANCY,
    TIMEOUT,
    VACANCY,
)


def configured_sensor(config: Mapping[str, Any]) -> str | None:
    """Return the first room sensor entity, including legacy dual-sensor keys."""
    rows = config.get("sensors")
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, str) and row:
                return row
            if isinstance(row, Mapping):
                entity_id = row.get("entity_id") or row.get("sensor")
                if isinstance(entity_id, str) and entity_id:
                    return entity_id
    for key in ("sensor", "activation_sensor", "clear_sensor", "door", "occupancy"):
        value = config.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _class_token(value: Any) -> str | None:
    if value is None:
        return None
    token = getattr(value, "value", value)
    return str(token) if token is not None else None


def is_door_sensor(hass: HomeAssistant | None, entity_id: str) -> bool:
    """Return whether this binary sensor is a door/window-style contact."""
    classes: list[str] = []
    if hass is not None:
        entry = er.async_get(hass).async_get(entity_id)
        if entry is not None:
            for value in (entry.device_class, entry.original_device_class):
                if token := _class_token(value):
                    classes.append(token)
        state = hass.states.get(entity_id)
        if state is not None and (
            token := _class_token(state.attributes.get("device_class"))
        ):
            classes.append(token)
    return any(item in DOOR_SENSOR_CLASSES for item in classes)


def apply_sensor_mode(
    values: dict[str, Any], *, hass: HomeAssistant | None = None
) -> dict[str, Any]:
    """Set turn_on / turn_off from the selected sensor (door contact vs occupancy)."""
    from .room_sensors import sensor_entries

    entries = sensor_entries(values)
    sensor = entries[0]["entity_id"] if entries else None
    if not sensor:
        values["turn_on"] = MANUAL
        if values.get("turn_off") != TIMEOUT or not values.get("timeout_minutes"):
            values["turn_off"] = MANUAL
        values.pop("sensors", None)
        return values

    values["sensor"] = sensor
    values["sensors"] = entries
    door_like = all(
        is_door_sensor(hass, entry["entity_id"])
        or values.get("door") == entry["entity_id"]
        for entry in entries
    )
    if door_like:
        values["turn_on"] = DOOR
        values["turn_off"] = DOOR_CLOSED
    else:
        values["turn_on"] = OCCUPANCY
        values["turn_off"] = VACANCY
    return values
