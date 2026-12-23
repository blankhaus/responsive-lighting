"""Named curve presets shared by rooms."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import time
from typing import Any
from uuid import uuid4

from .default_schedule import all_day_rows, default_rows, night_rows

DEFAULT_PRESET_ID = "default"
FULL_BRIGHTNESS_PRESET_ID = "full_brightness"
NIGHT_PRESET_ID = "night"
# Previous shipped label; existing installs still store this until normalize.
LEGACY_FULL_BRIGHTNESS_PRESET_NAME = "Full Brightness"
FULL_PRESET_NAME = "Full"
EVENT_POLICY_KEYS = (
    "lights_mode",
    "lights",
    "sensor_on",
    "vacancy_off",
    "vacancy_minutes",
    "shutoff",
    "ignore_sensor_after_manual_off",
    "light_colors",
)


def normalize_clock_time(value: Any) -> str:
    """Canonicalize clock times so ``09:00`` matches ``09:00:00``."""
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    try:
        return time.fromisoformat(text).strftime("%H:%M:%S")
    except ValueError:
        pass
    parts = text.split(":")
    if 2 <= len(parts) <= 3 and all(part.isdigit() for part in parts):
        hours, minutes = int(parts[0]), int(parts[1])
        seconds = int(parts[2]) if len(parts) == 3 else 0
        if 0 <= hours < 24 and 0 <= minutes < 60 and 0 <= seconds < 60:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return text


def _event_copy(rows: list | None) -> list[dict]:
    return deepcopy(list(rows or []))


def new_preset_id() -> str:
    """Return a unique preset id."""
    return uuid4().hex[:12]


def default_preset(config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return the built-in Default curve preset."""
    return {
        "id": DEFAULT_PRESET_ID,
        "name": "Default",
        "triggers": default_rows(config or {}),
    }


def full_brightness_preset(config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return the built-in Full curve preset (flat 100%)."""
    return {
        "id": FULL_BRIGHTNESS_PRESET_ID,
        "name": FULL_PRESET_NAME,
        "triggers": all_day_rows(config or {}),
    }


def night_preset(config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return the built-in Night curve preset (full brightness overnight)."""
    return {
        "id": NIGHT_PRESET_ID,
        "name": "Night",
        "triggers": night_rows(config or {}),
    }


def builtin_presets(config: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return the shipped curve presets for new Global Settings."""
    values = config or {}
    return [
        default_preset(values),
        full_brightness_preset(values),
        night_preset(values),
    ]


def _migrate_builtin_preset_names(presets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Show the current shipped label for unmodified built-in preset names."""
    for preset in presets:
        if (
            preset["id"] == FULL_BRIGHTNESS_PRESET_ID
            and preset["name"] == LEGACY_FULL_BRIGHTNESS_PRESET_NAME
        ):
            preset["name"] = FULL_PRESET_NAME
    return presets


def ensure_builtin_presets(
    presets: list[dict[str, Any]], config: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Append any missing shipped presets (keeps user order and edits)."""
    present = {preset["id"] for preset in presets}
    for builtin in builtin_presets(config):
        if builtin["id"] not in present:
            presets.append(builtin)
            present.add(builtin["id"])
    return _migrate_builtin_preset_names(presets)


def normalize_presets(
    raw: Any, *, fallback_config: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Normalize stored presets, migrating a legacy global triggers list."""
    fallback = fallback_config or {}
    if isinstance(raw, list) and raw:
        presets = []
        seen: set[str] = set()
        for index, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            preset_id = str(item.get("id") or new_preset_id())
            if preset_id in seen:
                preset_id = new_preset_id()
            seen.add(preset_id)
            name = str(item.get("name") or f"Preset {index + 1}").strip() or (
                f"Preset {index + 1}"
            )
            triggers = item.get("triggers")
            if not isinstance(triggers, list):
                triggers = default_rows(fallback)
            presets.append(
                {"id": preset_id, "name": name, "triggers": _event_copy(triggers)}
            )
        if presets:
            return ensure_builtin_presets(presets, fallback)
    if isinstance(fallback.get("triggers"), list):
        migrated = [
            {
                "id": DEFAULT_PRESET_ID,
                "name": "Default",
                "triggers": _event_copy(fallback["triggers"]),
            }
        ]
        return ensure_builtin_presets(migrated, fallback)
    return builtin_presets(fallback)


def preset_by_id(
    presets: list[dict[str, Any]], preset_id: str | None
) -> dict[str, Any] | None:
    """Return the preset with the given id."""
    if not preset_id:
        return None
    for preset in presets:
        if preset["id"] == preset_id:
            return preset
    return None


def event_match_key(row: Mapping[str, Any]) -> tuple:
    """Identify a schedule event across preset and room policy overlays."""
    anchor = row.get("anchor") or ""
    if anchor == "clock":
        return (
            "clock",
            normalize_clock_time(row.get("time")),
            str(row.get("name") or "").strip(),
        )
    return (anchor,)


def event_policies_from_rows(rows: Any) -> list[dict[str, Any]]:
    """Keep room-editable event fields keyed to the curve preset events."""
    policies: list[dict[str, Any]] = []
    if not isinstance(rows, list):
        return policies
    for row in rows:
        if not isinstance(row, dict) or not row.get("anchor"):
            continue
        policy: dict[str, Any] = {"anchor": row["anchor"]}
        if row["anchor"] == "clock":
            if row.get("time") is not None:
                policy["time"] = normalize_clock_time(row["time"]) or row["time"]
            if row.get("name"):
                policy["name"] = row["name"]
        for key in EVENT_POLICY_KEYS:
            if key not in row:
                continue
            if key == "light_colors":
                colors = row.get("light_colors") or {}
                if colors:
                    policy[key] = deepcopy(colors)
                continue
            policy[key] = deepcopy(row[key])
        policies.append(policy)
    return policies


def _policy_for_row(
    row: Mapping[str, Any],
    index: int,
    policies: list[Any],
    by_key: dict[tuple, Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    """Resolve a policy by match key, then same-anchor index as a fallback."""
    if policy := by_key.get(event_match_key(row)):
        return policy
    if index >= len(policies):
        return None
    candidate = policies[index]
    if (
        isinstance(candidate, dict)
        and candidate.get("anchor")
        and candidate.get("anchor") == row.get("anchor")
    ):
        return candidate
    return None


def apply_event_policies(
    triggers: list[dict[str, Any]], policies: Any
) -> list[dict[str, Any]]:
    """Overlay room light/sensor/timeout choices onto preset curve events."""
    if not isinstance(policies, list) or not policies:
        return triggers
    by_key = {
        event_match_key(policy): policy
        for policy in policies
        if isinstance(policy, dict) and policy.get("anchor")
    }
    merged_rows = []
    for index, row in enumerate(triggers):
        merged = deepcopy(row)
        policy = _policy_for_row(row, index, policies, by_key)
        if policy is None:
            merged_rows.append(merged)
            continue
        if "lights_mode" in policy:
            merged["lights_mode"] = policy["lights_mode"]
            if policy["lights_mode"] == "override":
                merged["lights"] = deepcopy(policy.get("lights") or [])
            else:
                merged.pop("lights", None)
        elif "lights" in policy:
            merged["lights_mode"] = "override"
            merged["lights"] = deepcopy(policy["lights"])
        for key in (
            "sensor_on",
            "vacancy_off",
            "vacancy_minutes",
            "shutoff",
            "ignore_sensor_after_manual_off",
            "light_colors",
        ):
            if key in policy:
                merged[key] = deepcopy(policy[key])
        merged_rows.append(merged)
    return merged_rows


def resolve_triggers(
    global_values: Mapping[str, Any],
    room: Mapping[str, Any] | None = None,
) -> tuple[str, list[dict]]:
    """Resolve the active preset id and its events for a room or global preview."""
    presets = normalize_presets(
        global_values.get("presets"), fallback_config=global_values
    )
    room = room or {}
    preset_id = room.get("preset_id")
    if preset := preset_by_id(presets, preset_id):
        triggers = _event_copy(preset["triggers"])
        return preset["id"], apply_event_policies(triggers, room.get("event_policies"))
    if room.get("inherit_events", True) is False and isinstance(
        room.get("triggers"), list
    ):
        # Legacy room-owned schedule until the user picks a preset.
        return "", _event_copy(room["triggers"])
    preset = preset_by_id(presets, DEFAULT_PRESET_ID) or presets[0]
    triggers = _event_copy(preset["triggers"])
    return preset["id"], apply_event_policies(triggers, room.get("event_policies"))
