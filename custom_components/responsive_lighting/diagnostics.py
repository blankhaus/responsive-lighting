"""Home Assistant diagnostics download for Responsive Lighting."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .controller import RoomController, scheduled_light_names
from .editor import GLOBAL_ID, global_config, global_presets
from .log_buffer import recent_logs
from .on_level import matter_calibration_for_lights

# No secrets today; keep the helper so future keys stay redacted consistently.
TO_REDACT = frozenset()


def _json_safe(value: Any) -> Any:
    """Return a JSON-serializable copy (tuples/sets become lists)."""
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, set):
        return [_json_safe(item) for item in sorted(value, key=repr)]
    return value


def _iso(stamp: float | None) -> str | None:
    if stamp is None:
        return None
    return datetime.fromtimestamp(stamp, UTC).isoformat()


def _manifest_version() -> str | None:
    try:
        import json

        data = json.loads((Path(__file__).parent / "manifest.json").read_text())
    except (OSError, ValueError, TypeError):
        return None
    version = data.get("version")
    return version if isinstance(version, str) else None


def _entry_snapshot(entry: ConfigEntry) -> dict[str, Any]:
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "unique_id": entry.unique_id,
        "state": entry.state.value
        if hasattr(entry.state, "value")
        else str(entry.state),
        "version": entry.version,
        "minor_version": entry.minor_version,
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": async_redact_data(dict(entry.options), TO_REDACT),
    }


def _light_states(hass: HomeAssistant, lights: set[str]) -> list[dict[str, Any]]:
    rows = []
    for entity_id in sorted(lights):
        state = hass.states.get(entity_id)
        rows.append(
            {
                "entity_id": entity_id,
                "state": state.state if state else None,
                "brightness": None
                if state is None
                else state.attributes.get("brightness"),
                "color_mode": None
                if state is None
                else state.attributes.get("color_mode"),
                "last_changed": None
                if state is None
                else state.last_changed.isoformat(),
                "last_updated": None
                if state is None
                else state.last_updated.isoformat(),
                "context_id": None if state is None else state.context.id,
                "context_parent_id": None if state is None else state.context.parent_id,
                "context_user_id": None if state is None else state.context.user_id,
            }
        )
    return rows


def _sensor_state(hass: HomeAssistant, entity_id: str | None) -> dict[str, Any] | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    return {
        "entity_id": entity_id,
        "state": state.state if state else None,
        "last_changed": None if state is None else state.last_changed.isoformat(),
        "last_updated": None if state is None else state.last_updated.isoformat(),
    }


def _schedule_preview(room: RoomController, now: float) -> dict[str, Any]:
    """Return a compact schedule snapshot for the download pack.

    Drop dense chart series (minutes / brightness / clock_labels). Those arrays
    are only needed by the live editor chart and can make Companion downloads
    large and slow over mobile links.
    """
    preview = room.preview
    if not preview:
        day = room.schedule.local(now).date()
        preview = room.schedule.preview(
            day, lambda lights: scheduled_light_names(room.hass, lights)
        )
    compact = {
        key: value
        for key, value in preview.items()
        if key not in {"minutes", "brightness", "clock_labels", "ticks", "tick_labels"}
    }
    compact["sample_count"] = len(preview.get("minutes") or [])
    return _json_safe(compact)


def _shutoff_status(room: RoomController, now: float) -> dict[str, Any]:
    due = room.schedule.scheduled_shutoff(now)
    last = room.memory.last_scheduled_off
    pending = due is not None and due > last
    unavailable = sorted(
        entity_id
        for entity_id in room.lights
        if (state := room.hass.states.get(entity_id)) is None
        or state.state not in (STATE_ON, STATE_OFF)
    )
    off_deadline = room._off_deadline(now)
    next_stamp, next_label = room.schedule.next_change(now)
    return {
        "plan": room.memory.shutoff_plan,
        "last_scheduled_off": _iso(last or None),
        "due": _iso(due),
        "pending": pending,
        "waiting_on_unavailable_lights": unavailable if pending else [],
        "door_closed_at": _iso(room.memory.door_closed_at),
        "timeout_started_at": _iso(room.memory.timeout_started_at),
        "off_deadline": _iso(off_deadline),
        "sensor_clear_allowed": room.sensor_clear_off_allowed(now),
        "active_scheduled_point": room.schedule.active_change(now),
        "next_scheduled_event": {
            "at": _iso(next_stamp),
            "label": next_label,
        },
    }


def _room_pack(
    hass: HomeAssistant, entry: ConfigEntry[RoomController]
) -> dict[str, Any]:
    room = entry.runtime_data
    now = dt_util.utcnow().timestamp()
    area = ar.async_get(hass).async_get_area(room.config.get("area"))
    hold = room.active_hold_until
    return {
        "area": {
            "id": room.config.get("area"),
            "name": area.name if area else None,
        },
        "config": async_redact_data(dict(room.config), TO_REDACT),
        "settings": {
            "turn_on": room.settings.turn_on,
            "turn_off": room.settings.turn_off,
            "day_vacancy_seconds": room.settings.day_vacancy,
            "door_delay_seconds": room.settings.door_delay,
            "timeout_seconds": room.settings.timeout,
            "manual_hold_seconds": room.settings.manual_hold,
            "transition_seconds": room.settings.transition,
            "min_brightness": room.settings.min_brightness,
            "max_brightness": room.settings.max_brightness,
        },
        "state": {
            "brightness": room.brightness,
            "lights_on": room.lights_on,
            "lights": sorted(room.lights),
            "default_lights": sorted(room.default_lights),
            "activation_sensor": _sensor_state(hass, room.activation_sensor),
            "clear_sensor": _sensor_state(hass, room.clear_sensor),
            "sensors": [
                {
                    **_sensor_state(hass, entity_id),
                    "flag": room.room_flag_state(now)["flags"].get(entity_id),
                }
                for entity_id in sorted(room.sensor_ids)
            ],
            "room_occupied": room.room_flag_state(now)["occupied"],
            "active_hold_until": _iso(hold),
            "manual_brightness_lights": sorted(room.memory.dimmed_at),
            "memory": {
                **room.memory.serialize(),
                "hold_until": _iso(room.memory.hold_until or None),
                "last_scheduled_off": _iso(room.memory.last_scheduled_off or None),
                "door_closed_at": _iso(room.memory.door_closed_at),
                "timeout_started_at": _iso(room.memory.timeout_started_at),
                "ignore_sensor_until": _iso(room.memory.ignore_sensor_until or None),
                "dimmed_at": {
                    entity_id: _iso(stamp)
                    for entity_id, stamp in sorted(room.memory.dimmed_at.items())
                },
            },
            "light_states": _light_states(hass, room.lights),
        },
        "schedule_preview": _schedule_preview(room, now),
        "shutoff": _shutoff_status(room, now),
        "matter_calibration": matter_calibration_for_lights(hass, room.lights),
        "recent_activity": room.activity.records(),
    }


def _global_pack(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    return {
        "global_settings": async_redact_data(global_config(hass), TO_REDACT),
        "presets": global_presets(hass),
        "note": "Global Settings has no room runtime, shutoff status, or Matter calibration.",
    }


def build_diagnostics_pack(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Build one self-contained dump for download or copy/paste support."""
    pack: dict[str, Any] = {
        "integration": {
            "domain": DOMAIN,
            "version": _manifest_version(),
            "generated_at": dt_util.utcnow().isoformat(),
        },
        "entry": _entry_snapshot(entry),
    }
    try:
        if entry.unique_id == GLOBAL_ID:
            pack["recent_errors_warnings"] = recent_logs(hass)
            pack.update(_global_pack(hass, entry))
            return _json_safe(pack)
        if getattr(entry, "runtime_data", None) is None:
            pack["recent_errors_warnings"] = recent_logs(
                hass, area=entry.data.get("area") or entry.unique_id
            )
            pack["note"] = "Room entry has no runtime data (not loaded)."
            return _json_safe(pack)
        room = entry.runtime_data
        pack["recent_errors_warnings"] = recent_logs(
            hass, area=room.config.get("area"), lights=room.lights
        )
        pack.update(_room_pack(hass, entry))
    except Exception as err:  # noqa: BLE001 - download must still return a file
        pack.setdefault("recent_errors_warnings", recent_logs(hass))
        pack["diagnostics_error"] = f"{type(err).__name__}: {err}"
    return _json_safe(pack)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (Download diagnostics in the UI)."""
    # Pack builders stay on the event loop (hass registries/states are not
    # thread-safe). Never call into the Matter chip stack from this path, and
    # keep the pack compact so Companion downloads finish promptly.
    return build_diagnostics_pack(hass, entry)


async def async_get_device_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry, device: dr.DeviceEntry
) -> dict[str, Any]:
    """Return the same pack from the virtual room device page."""
    pack = await async_get_config_entry_diagnostics(hass, entry)
    pack["device"] = {
        "id": device.id,
        "name": device.name,
        "area_id": device.area_id,
        "identifiers": [list(item) for item in device.identifiers],
        "entities": [
            {
                "entity_id": entity.entity_id,
                "domain": entity.domain,
                "unique_id": entity.unique_id,
                "disabled": bool(entity.disabled),
            }
            for entity in sorted(
                er.async_entries_for_device(
                    er.async_get(hass), device.id, include_disabled_entities=True
                ),
                key=lambda item: item.entity_id,
            )
        ],
    }
    return pack
