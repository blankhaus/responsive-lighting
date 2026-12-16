"""Discover and resolve room lighting fixtures for a Home Assistant area."""

from collections.abc import Iterable
from typing import Any

from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

# Primary entity domains that can share a room-lighting device (bulb, switch,
# fan+light, floodlight cam, LED controller). Anything outside this set means
# the device is a different kind of appliance.
_LIGHTING_DEVICE_DOMAINS = frozenset(
    {
        "binary_sensor",
        "button",
        "camera",
        "event",
        "fan",
        "light",
        "number",
        "scene",
        "select",
        "sensor",
        "siren",
        "switch",
        "update",
    }
)
_LIGHTING_ACTUATORS = frozenset({"fan", "light", "switch"})


def expand_lights(
    hass: HomeAssistant, roots: Iterable[str]
) -> tuple[set[str], set[str]]:
    """Resolve configured lights and nested groups into uniquely managed fixtures."""
    fixtures: set[str] = set()
    groups: set[str] = set()
    seen: set[str] = set()
    remaining = list(roots)
    registry = er.async_get(hass)
    while remaining:
        entity_id = remaining.pop()
        if entity_id in seen:
            continue
        seen.add(entity_id)
        state = hass.states.get(entity_id)
        members = state.attributes.get(ATTR_ENTITY_ID) if state else None
        entry = registry.async_get(entity_id)
        if isinstance(members, (tuple, list)):
            groups.add(entity_id)
            remaining.extend(member for member in members if isinstance(member, str))
        elif entity_id.startswith("group.") or (entry and entry.platform == "group"):
            groups.add(entity_id)
        elif entity_id.startswith("light."):
            fixtures.add(entity_id)
    return fixtures, groups


def _primary_device_entities(
    registry: er.EntityRegistry, device_id: str
) -> list[er.RegistryEntry]:
    """Return enabled, user-visible, non-config/diagnostic entities on a device."""
    return [
        entry
        for entry in registry.entities.get_entries_for_device_id(device_id)
        if not entry.disabled_by
        and entry.entity_category is None
        and entry.hidden_by is None
    ]


def _device_hosts_room_lights(hass: HomeAssistant, device_id: str) -> bool:
    """Return whether a device is a lighting fixture host, not a hub/appliance.

    Hub devices (referenced by other devices via ``via_device_id``) only expose
    indicator or status lights. Appliances such as printers expose many primary
    non-light entities; their LEDs are not room lighting.
    """
    devices = dr.async_get(hass)
    # Iterate DeviceRegistry.devices (values/mapping access is deprecated).
    if any(device.via_device_id == device_id for device in devices.devices):
        return False

    primary = _primary_device_entities(er.async_get(hass), device_id)
    if not primary:
        return True

    domains = {entry.domain for entry in primary}
    if not domains.issubset(_LIGHTING_DEVICE_DOMAINS):
        return False

    lights = sum(1 for entry in primary if entry.domain == "light")
    others = sum(1 for entry in primary if entry.domain not in _LIGHTING_ACTUATORS)
    # Secondary LEDs on sensor-heavy devices (printers, hubs-as-appliances).
    if lights and others >= 3 and others > lights:
        return False
    return True


def is_room_light(hass: HomeAssistant, entry: er.RegistryEntry) -> bool:
    """Return whether an entity should be managed as a room light.

    Matches Home Assistant area targeting for config/diagnostic and hidden
    entities, and also skips lights that live on hubs or non-lighting devices.
    """
    if entry.domain != "light" or entry.disabled_by or entry.platform == DOMAIN:
        return False
    # Same rule HA uses when expanding area/device targets.
    if entry.entity_category is not None or entry.hidden_by is not None:
        return False
    if entry.device_id and not _device_hosts_room_lights(hass, entry.device_id):
        return False
    return True


def area_light_ids(hass: HomeAssistant, area_id: str | None) -> list[str]:
    """Return enabled room-light entity ids assigned to an area."""
    if not area_id:
        return []
    registry = er.async_get(hass)
    lights = []
    for entry in registry.entities.values():
        if not is_room_light(hass, entry):
            continue
        if er.async_get_effective_area_id(hass, entry) != area_id:
            continue
        lights.append(entry.entity_id)
    return sorted(lights)


def managed_light_ids(hass: HomeAssistant, config: dict[str, Any]) -> list[str]:
    """Prefer area lights; fall back to a saved list for tests and legacy rooms."""
    if lights := area_light_ids(hass, config.get("area")):
        return lights
    return [
        entity_id
        for entity_id in (config.get("lights") or [])
        if isinstance(entity_id, str)
    ]


def scheduled_light_names(hass: HomeAssistant, selection: Iterable[str]) -> list[str]:
    """Name each fixture in a scheduled light selection for the chart."""
    fixtures, _ = expand_lights(hass, selection)
    return sorted(
        state.name if (state := hass.states.get(entity_id)) else entity_id
        for entity_id in fixtures
    )
