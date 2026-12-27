"""Global defaults, room editor schema, and read-only schedule previews."""

from collections.abc import Mapping
from copy import deepcopy
from math import isfinite
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import Selector
from homeassistant.util import dt as dt_util

from .brightness import (
    absolute_for_room,
    normalize_light_ranges,
    room_range,
)
from .color import (
    color_from_event,
    normalize_light_colors,
    strip_event_level_color,
)
from .const import (
    ALLOW,
    BLOCK,
    DEFAULTS,
    DOMAIN,
    DOOR_CLOSED,
    MANUAL,
    ROOM_EDITOR_URL,
    VACANCY,
)
from .controller import (
    area_light_ids,
    expand_lights,
    is_room_light,
    managed_light_ids,
    schedule_for_room,
    scheduled_light_names,
)
from .default_schedule import default_rows
from .presets import (
    DEFAULT_PRESET_ID,
    event_match_key,
    event_policies_from_rows,
    normalize_presets,
    preset_by_id,
    resolve_triggers,
)
from .schedule import Settings
from .sensor_mode import apply_sensor_mode
from .timeline import SOLAR_LABELS, Change

GLOBAL_ID = "responsive_lighting_global_defaults"
FIELDS = {
    "manual_hold_minutes": ("Manual Change Hold Duration", 0, 240, 0.5, "min"),
    "transition_seconds": ("Brightness Fade Duration", 0, 45, 1, "s"),
    "day_vacancy_minutes": ("Default Inactivity Timeout", 0, 240, 0.5, "min"),
}
GUARDED_FIELDS = {
    "timeout_minutes": ("Shutoff Timeout", 0, 240, 0.5, "min"),
    "door_close_seconds": ("Default Inactivity Timeout", 0, 600, 1, "s"),
}
ENTITY = vol.Match(r"^light\.[a-z0-9_]+$")
BINARY = vol.Match(r"^binary_sensor\.[a-z0-9_]+$")
EVENT_FIELDS = (
    "anchor",
    "time",
    "name",
    "brightness",
    "brightness_level",
    "brightness_change",
    "curve_shape",
    "curve_ratio",
    "lights_mode",
    "lights",
    "sensor_on",
    "vacancy_off",
    "vacancy_minutes",
    "shutoff",
    "ignore_sensor_after_manual_off",
    "light_colors",
)


def _event_rows(rows: list[dict]) -> list[dict]:
    cleaned = []
    for row in rows:
        item = {key: deepcopy(row[key]) for key in EVENT_FIELDS if key in row}
        strip_event_level_color(item)
        cleaned.append(item)
    return cleaned


def _number(value: Any, low: float, high: float) -> float:
    if (
        type(value) not in (int, float)
        or not isfinite(value)
        or not low <= value <= high
    ):
        raise vol.Invalid(f"Enter a number from {low:g} to {high:g}.")
    return value


def _event(row: dict, *, global_defaults: bool) -> None:
    event = Change.from_config(row)
    if event.brightness is not None:
        _number(row["brightness"], 1, 100)
    if event.vacancy_delay is not None:
        _number(row["vacancy_minutes"], 0, 240)
    if event.lights:
        if global_defaults:
            raise vol.Invalid("Choose specific event lights in Room Settings.")
        for entity_id in event.lights:
            ENTITY(entity_id)
    try:
        color_from_event(row)
        if "light_colors" in row:
            normalize_light_colors(row.get("light_colors"))
    except ValueError as err:
        raise vol.Invalid(str(err)) from err
    if row.get("sensor_on") not in (None, "keep", ALLOW, BLOCK) or row.get(
        "vacancy_off"
    ) not in (None, "keep", ALLOW, BLOCK):
        raise vol.Invalid("Choose a valid sensor rule.")
    if "ignore_sensor_after_manual_off" in row and type(
        row["ignore_sensor_after_manual_off"]
    ) is not bool:
        raise vol.Invalid("Choose whether to ignore the sensor after a manual turn-off.")


def _light_capabilities(state) -> dict[str, Any]:
    modes = set((state.attributes.get("supported_color_modes") if state else None) or ())
    return {
        "supports_color_temp": "color_temp" in modes,
        "supports_hs": bool(modes & {"hs", "xy", "rgb", "rgbw", "rgbww"}),
        "min_color_temp_kelvin": state.attributes.get("min_color_temp_kelvin")
        if state
        else None,
        "max_color_temp_kelvin": state.attributes.get("max_color_temp_kelvin")
        if state
        else None,
    }


def area_lights(hass: HomeAssistant, area_id: str | None) -> list[dict[str, Any]]:
    """Return enabled lights assigned to an area with entity and device names."""
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    lights = []
    for entity_id in area_light_ids(hass, area_id):
        entry = registry.async_get(entity_id)
        state = hass.states.get(entity_id)
        name = (
            state.name
            if state is not None
            else (
                (entry.name or entry.original_name or entity_id)
                if entry is not None
                else entity_id
            )
        )
        device_name = None
        if entry is not None and entry.device_id is not None:
            device = devices.async_get(entry.device_id)
            if device is not None:
                device_name = device.name_by_user or device.name
        lights.append(
            {
                "entity_id": entity_id,
                "name": name,
                "device_name": device_name or name,
                **_light_capabilities(state),
            }
        )
    return sorted(
        lights,
        key=lambda item: (
            (item.get("device_name") or item["name"]).casefold(),
            item["name"].casefold(),
        ),
    )


def _drop_matching_preset_colors(
    policies: list[dict[str, Any]], base_triggers: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Strip legacy event-wide colour and omit per-light colour that only repeats the preset."""
    by_key = {
        event_match_key(row): row
        for row in base_triggers
        if isinstance(row, dict) and row.get("anchor")
    }
    cleaned: list[dict[str, Any]] = []
    for policy in policies:
        item = deepcopy(policy)
        strip_event_level_color(item)
        base = by_key.get(event_match_key(item))
        if base is not None and item.get("light_colors"):
            base_colors = base.get("light_colors") or {}
            kept = {
                entity_id: color
                for entity_id, color in item["light_colors"].items()
                if base_colors.get(entity_id) != color
            }
            if kept:
                item["light_colors"] = kept
            else:
                item.pop("light_colors", None)
        cleaned.append(item)
    return cleaned


def _validate_events(
    rows: Any, *, global_defaults: bool, allowed_event_lights: set[str] | None
) -> None:
    if rows is not None and not isinstance(rows, list):
        raise vol.Invalid("Invalid event list.")
    for row in rows or []:
        if not isinstance(row, dict):
            raise vol.Invalid("Invalid event.")
        try:
            _event(row, global_defaults=global_defaults)
            if allowed_event_lights is not None:
                if row.get("lights_mode") == "override":
                    for entity_id in row.get("lights") or []:
                        if entity_id not in allowed_event_lights:
                            raise vol.Invalid(
                                "Event lights must be lights from this room."
                            )
                for entity_id in (row.get("light_colors") or {}):
                    if entity_id not in allowed_event_lights:
                        raise vol.Invalid(
                            "Event light colours must use lights from this room."
                        )
        except (KeyError, TypeError, ValueError) as err:
            raise vol.Invalid(
                "Check the clock time, brightness, and selected lights on each event."
            ) from err


def validate_editor(
    values: dict, *, global_defaults: bool, hass: HomeAssistant | None = None
) -> None:
    if not isinstance(values, dict):
        raise vol.Invalid("Invalid settings.")
    for key, (_, low, high, _, _) in (FIELDS | GUARDED_FIELDS).items():
        if values.get(key) is not None:
            _number(values[key], low, high)
    try:
        ranges = normalize_light_ranges(values.get("light_ranges"))
        colors = normalize_light_colors(values.get("light_colors"))
    except ValueError as err:
        raise vol.Invalid(str(err)) from err
    if global_defaults:
        presets = normalize_presets(values.get("presets"), fallback_config=values)
        if not presets:
            raise vol.Invalid("Add at least one curve preset.")
        names = [preset["name"].casefold() for preset in presets]
        if len(names) != len(set(names)):
            raise vol.Invalid("Give each curve preset a unique name.")
        for preset in presets:
            _validate_events(preset["triggers"], global_defaults=True, allowed_event_lights=None)
        if isinstance(values.get("triggers"), list):
            _validate_events(
                values["triggers"],
                global_defaults=True,
                allowed_event_lights=None,
            )
        return
    if hass is None:
        lights = [
            entity_id
            for entity_id in (values.get("lights") or [])
            if isinstance(entity_id, str)
        ]
    else:
        lights = managed_light_ids(hass, values)
    if not lights:
        raise vol.Invalid("This room needs at least one light in its area.")
    allowed = set(lights)
    for entity_id in ranges:
        if entity_id not in allowed:
            raise vol.Invalid(f"{entity_id} is not a light in this room.")
    for entity_id in colors:
        if entity_id not in allowed:
            raise vol.Invalid(f"{entity_id} is not a light in this room.")
    for key in ("sensor", "activation_sensor", "clear_sensor"):
        if values.get(key):
            BINARY(values[key])
    if isinstance(values.get("sensors"), list):
        seen: set[str] = set()
        for row in values["sensors"]:
            entity_id = row.get("entity_id") if isinstance(row, dict) else row
            if not entity_id:
                continue
            BINARY(entity_id)
            if entity_id in seen:
                raise vol.Invalid("Each room trigger can be added only once.")
            seen.add(entity_id)
            if isinstance(row, dict):
                if row.get("active_state") not in (None, "on", "off"):
                    raise vol.Invalid("Choose which trigger state counts as active.")
                for key in ("on_seconds", "off_seconds"):
                    if row.get(key) not in (None, ""):
                        _number(row[key], 0, 86400)
    if isinstance(values.get("triggers"), list):
        _validate_events(
            values["triggers"],
            global_defaults=False,
            allowed_event_lights=allowed,
        )
        return
    if not values.get("preset_id") and values.get("inherit_events", True) is False:
        # Legacy custom schedule is still accepted until a preset is chosen.
        _validate_events(
            values.get("triggers"),
            global_defaults=False,
            allowed_event_lights=allowed,
        )
        return
    # Missing preset_id defaults to the built-in Default curve.


class RoomSettingsSelector(Selector):
    """Render the editor as one Home Assistant flow field."""

    selector_type = "responsive-lighting-room-editor"

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def __call__(self, data: Any) -> dict:
        # Report validation errors through the flow so it can return the draft.
        return vol.Schema(dict)(data)


def global_config(hass: HomeAssistant) -> dict[str, Any]:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.unique_id == GLOBAL_ID and not entry.disabled_by:
            return dict(entry.data) | dict(entry.options)
    return {}


def global_presets(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return normalized curve presets from Global Settings."""
    globals_ = global_config(hass)
    return normalize_presets(globals_.get("presets"), fallback_config=globals_)


def available_room_areas(hass: HomeAssistant) -> dict[str, str]:
    """Return unconfigured areas with at least one managed room light."""
    configured = set()
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.unique_id != GLOBAL_ID:
            configured.update(
                (entry.unique_id, entry.options.get("area", entry.data.get("area")))
            )

    registry = er.async_get(hass)

    def managed_member(entity_id: str) -> bool:
        if (entry := registry.async_get(entity_id)) is not None:
            return is_room_light(hass, entry)
        return entity_id.startswith("light.") and hass.states.get(entity_id) is not None

    lit_areas = set()
    for entry in registry.entities.values():
        if entry.disabled_by or entry.domain not in ("light", "group"):
            continue
        area_id = er.async_get_effective_area_id(hass, entry)
        if not area_id or area_id in configured or area_id in lit_areas:
            continue
        if entry.domain == "light":
            if is_room_light(hass, entry):
                lit_areas.add(area_id)
        elif any(
            managed_member(light) for light in expand_lights(hass, [entry.entity_id])[0]
        ):
            lit_areas.add(area_id)

    return {
        area.id: area.name
        for area in sorted(
            ar.async_get(hass).async_list_areas(), key=lambda area: area.name.casefold()
        )
        if area.id in lit_areas
    }


def effective_config(global_values: Mapping, room: Mapping) -> dict:
    """Resolve inherited settings while retaining the stored room overrides."""
    settings = DEFAULTS | dict(global_values)
    values = DEFAULTS | dict(room)
    for key in FIELDS:
        initial = DEFAULTS[key]
        if values.get(key) is None:
            values[key] = settings.get(key, initial)
    # Brightness range is per-light; keep 1–100 as the blank-light fallback.
    for key in ("min_brightness", "max_brightness"):
        if values.get(key) is None:
            values[key] = DEFAULTS[key]
    preset_id, triggers = resolve_triggers(global_values, values)
    values["preset_id"] = preset_id or values.get("preset_id") or DEFAULT_PRESET_ID
    values["triggers"] = triggers
    return values


def room_draft(config: Mapping) -> dict:
    """Map previous occupancy/door selections into the common editor."""
    draft = dict(config)
    turn_on = draft.get("turn_on", MANUAL)
    turn_off = draft.get("turn_off", MANUAL)
    if not draft.get("sensor"):
        draft["sensor"] = (
            draft.get("activation_sensor")
            or draft.get("clear_sensor")
            or draft.get(turn_on)
            or draft.get({VACANCY: "occupancy", DOOR_CLOSED: "door"}.get(turn_off))
        )
    from .room_sensors import sensor_entries

    draft["sensors"] = sensor_entries(draft)
    try:
        draft["light_ranges"] = normalize_light_ranges(draft.get("light_ranges"))
    except ValueError:
        draft["light_ranges"] = {}
    try:
        draft["light_colors"] = normalize_light_colors(draft.get("light_colors"))
    except ValueError:
        draft["light_colors"] = {}
    if not draft.get("preset_id"):
        if draft.get("inherit_events", True) or not draft.get("triggers"):
            draft["preset_id"] = DEFAULT_PRESET_ID
        # else: legacy custom schedule; UI prompts for a preset
    draft.pop("triggers", None)
    draft.pop("inherit_events", None)
    return draft


def global_draft(config: Mapping) -> dict:
    """Prepare Global Settings for the editor, including named presets."""
    draft = dict(config)
    presets = normalize_presets(draft.get("presets"), fallback_config=draft)
    draft["presets"] = presets
    draft["editing_preset_id"] = (
        draft.get("editing_preset_id")
        if preset_by_id(presets, draft.get("editing_preset_id"))
        else presets[0]["id"]
    )
    editing = preset_by_id(presets, draft["editing_preset_id"])
    draft["triggers"] = _event_rows(editing["triggers"]) if editing else []
    return draft


def apply_draft(
    config: Mapping,
    draft: dict,
    *,
    global_defaults: bool,
    hass: HomeAssistant | None = None,
) -> dict:
    validate_editor(draft, global_defaults=global_defaults, hass=hass)
    values = dict(config)
    for key in FIELDS:
        values[key] = draft.get(key)
        if global_defaults and values[key] is None:
            values[key] = DEFAULTS[key]
    # Min/max brightness are per-light only; drop legacy shared range fields.
    values.pop("min_brightness", None)
    values.pop("max_brightness", None)
    if global_defaults:
        presets = normalize_presets(draft.get("presets"), fallback_config=draft)
        editing_id = draft.get("editing_preset_id")
        if editing := preset_by_id(presets, editing_id):
            if isinstance(draft.get("triggers"), list):
                editing["triggers"] = _event_rows(draft["triggers"])
        values["presets"] = presets
        values.pop("triggers", None)
        values.pop("light_ranges", None)
        values.pop("light_colors", None)
        values.pop("editing_preset_id", None)
        return values
    values.update(
        preset_id=draft.get("preset_id") or DEFAULT_PRESET_ID,
        sensor=draft.get("sensor")
        or draft.get("activation_sensor")
        or draft.get("clear_sensor")
        or None,
        sensors=draft.get("sensors"),
        light_ranges=normalize_light_ranges(draft.get("light_ranges")),
        light_colors=normalize_light_colors(draft.get("light_colors")),
    )
    if isinstance(draft.get("triggers"), list):
        values["event_policies"] = event_policies_from_rows(draft["triggers"])
    elif isinstance(draft.get("event_policies"), list):
        values["event_policies"] = event_policies_from_rows(draft["event_policies"])
    else:
        values.pop("event_policies", None)
    if isinstance(values.get("event_policies"), list) and hass is not None:
        _, base_triggers = resolve_triggers(
            global_config(hass),
            {**values, "event_policies": []},
        )
        values["event_policies"] = _drop_matching_preset_colors(
            values["event_policies"], base_triggers
        )
    values.pop("activation_sensor", None)
    values.pop("clear_sensor", None)
    values.pop("inherit_events", None)
    values.pop("triggers", None)
    if area_id := draft.get("area") or values.get("area"):
        values["area"] = area_id
    if hass is not None:
        values["lights"] = managed_light_ids(hass, values) or list(
            draft.get("lights") or values.get("lights") or []
        )
    else:
        values["lights"] = list(draft.get("lights") or values.get("lights") or [])
    if not values.get("timeout_minutes") and draft.get("timeout_minutes"):
        values["timeout_minutes"] = draft["timeout_minutes"]
    apply_sensor_mode(values, hass=hass)
    for key in GUARDED_FIELDS:
        if key in draft:
            values[key] = draft[key]
    return values


def _map_preview_brightness(chart: dict, config: Mapping[str, Any]) -> dict:
    """Show absolute brightness on the chart using the room or global range."""
    low, high = room_range(config)
    chart = deepcopy(chart)
    chart["brightness"] = [
        absolute_for_room(config, level) if level is not None else None
        for level in chart.get("brightness", [])
    ]
    chart["brightness_range"] = [low, high]
    for point in chart.get("event_points", []):
        relative = point.get("brightness")
        if relative is not None:
            point["relative_brightness"] = relative
            point["brightness"] = absolute_for_room(config, relative)
    return chart


def _editable_events(rows: list[dict], chart: dict) -> list[dict]:
    """Give older partial events explicit editable rules without changing the preview."""
    points = {point["index"]: point for point in chart["event_points"]}
    result = _event_rows(rows)
    for index, row in enumerate(result):
        if (point := points.get(index)) is None:
            continue
        for key, attribute in (
            ("sensor_on", "sensor_on_rule"),
            ("vacancy_off", "sensor_off_rule"),
        ):
            if row.get(key) not in (ALLOW, BLOCK):
                row[key] = ALLOW if point[attribute] else BLOCK
        if row.get("lights_mode") not in ("default", "override"):
            if lights := point["light_selection"]:
                row["lights_mode"] = "override"
                row["lights"] = list(lights)
            else:
                row["lights_mode"] = "default"
        if "vacancy_minutes" not in row:
            effective = point["inactivity_minutes"]
            row["vacancy_minutes"] = (
                effective if effective != chart["default_inactivity_minutes"] else None
            )
        if not isinstance(row.get("ignore_sensor_after_manual_off"), bool):
            row["ignore_sensor_after_manual_off"] = bool(
                point.get("ignore_sensor_after_manual_off")
            )
    return result


def _sorted_trigger_rows(schedule, rows: list[dict]) -> list[dict]:
    """Order editable events by the time they fire on the current local day."""
    if len(rows) <= 1:
        return list(rows)
    day = schedule.local(dt_util.utcnow().timestamp()).date()
    stamps = {id(change): at for at, change in schedule._events_for_day(day)}
    ordered = sorted(
        (
            (stamps.get(id(change), float(index)), index, row)
            for index, (row, change) in enumerate(zip(rows, schedule.changes, strict=True))
        ),
        key=lambda item: item[:2],
    )
    return [row for _, _, row in ordered]


def preview(
    hass: HomeAssistant, global_values: dict, values: dict, *, defaults: bool
) -> dict:
    if defaults:
        config = DEFAULTS | values
        presets = normalize_presets(config.get("presets"), fallback_config=config)
        editing_id = values.get("editing_preset_id")
        editing = preset_by_id(presets, editing_id) or presets[0]
        if isinstance(values.get("triggers"), list):
            editing = {**editing, "triggers": _event_rows(values["triggers"])}
            presets = [
                editing if preset["id"] == editing["id"] else preset
                for preset in presets
            ]
        config["presets"] = presets
        config["triggers"] = _event_rows(editing["triggers"])
        config["editing_preset_id"] = editing["id"]
    else:
        merged = {**global_values}
        if values.get("presets") is not None:
            # Preview may include an unsaved global draft when editing rooms mid-flight.
            merged["presets"] = values["presets"]
        room_values = dict(values)
        if isinstance(values.get("triggers"), list):
            # Room editor drafts policy edits as triggers while the curve stays on the preset.
            room_values["event_policies"] = event_policies_from_rows(values["triggers"])
        config = effective_config(merged, room_values)
        config = {
            **config,
            "lights": managed_light_ids(hass, config)
            or list(config.get("lights") or []),
        }
        presets = normalize_presets(merged.get("presets"), fallback_config=merged)
    schedule = schedule_for_room(hass, Settings.from_config(config), config)
    sorted_rows = _sorted_trigger_rows(schedule, config["triggers"])
    if sorted_rows != config["triggers"]:
        config = {**config, "triggers": sorted_rows}
        schedule = schedule_for_room(hass, Settings.from_config(config), config)
        if defaults:
            editing_id = config.get("editing_preset_id")
            config["presets"] = [
                (
                    {**preset, "triggers": sorted_rows}
                    if preset["id"] == editing_id
                    else preset
                )
                for preset in config["presets"]
            ]
    day = schedule.local(dt_util.utcnow().timestamp()).date()
    chart = _map_preview_brightness(
        schedule.preview(day, lambda lights: scheduled_light_names(hass, lights)),
        config,
    )
    area = None if defaults else area_lights(hass, config.get("area"))
    ranges = config.get("light_ranges") or {}
    colors = config.get("light_colors") or {}
    return {
        "schedule": chart,
        "events": _editable_events(config["triggers"], chart),
        "presets": [
            {"id": preset["id"], "name": preset["name"]}
            for preset in (
                config.get("presets")
                if defaults
                else presets
            )
        ],
        "editing_preset_id": config.get("editing_preset_id") if defaults else None,
        "area_lights": [
            {
                **item,
                "min": (ranges.get(item["entity_id"]) or {}).get("min"),
                "max": (ranges.get(item["entity_id"]) or {}).get("max"),
                "color": colors.get(item["entity_id"]),
            }
            for item in (area or [])
        ],
    }


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/settings_preview",
        vol.Required("draft"): dict,
        vol.Required("defaults"): bool,
        vol.Optional("entry_id"): str,
    }
)
@callback
def ws_settings_preview(hass, connection, message):
    """Evaluate the current draft without saving or touching the room controller."""
    defaults = message["defaults"]
    entry = hass.config_entries.async_get_entry(message.get("entry_id", ""))
    saved = (
        {}
        if entry is None or entry.domain != DOMAIN
        else dict(entry.data) | dict(entry.options)
    )
    try:
        draft = message["draft"]
        values = apply_draft(saved, draft, global_defaults=defaults, hass=hass)
        if defaults:
            result = preview(
                hass,
                values,
                {
                    **values,
                    "editing_preset_id": draft.get("editing_preset_id"),
                    "triggers": draft.get("triggers"),
                },
                defaults=True,
            )
        else:
            result = preview(hass, global_config(hass), values, defaults=False)
    except (vol.Invalid, KeyError, TypeError, ValueError) as err:
        connection.send_error(message["id"], "invalid_settings", str(err))
        return
    connection.send_result(message["id"], result)


def editor_descriptor(hass, config, *, defaults, new, entry_id=None) -> dict:
    """Describe the initial editor state and editable settings."""
    globals_ = global_config(hass)
    excluded_areas = []
    if new and not defaults:
        available = available_room_areas(hass)
        excluded_areas = [
            area.id
            for area in ar.async_get(hass).async_list_areas()
            if area.id not in available
        ]
    source = global_draft(config) if defaults else room_draft(config)
    result = preview(hass, globals_, source if defaults else config, defaults=defaults)
    return {
        "defaults": defaults,
        "new": new,
        "entryId": entry_id,
        "editorUrl": hass.data.get(ROOM_EDITOR_URL),
        "excludedAreas": excluded_areas,
        "fields": FIELDS,
        "guarded": GUARDED_FIELDS,
        "globalValues": {
            key: globals_.get(key, DEFAULTS[key])
            for key in (*FIELDS, "min_brightness", "max_brightness")
        },
        "presets": result.get("presets")
        or [
            {"id": preset["id"], "name": preset["name"]}
            for preset in global_presets(hass)
        ],
        "anchors": {"clock": "Clock Time"} | SOLAR_LABELS,
        "areaLights": result.get("area_lights", []),
        "preview": result,
    }
