"""Set the default brightness for plain turn-ons on supported Matter lights."""

import logging
from asyncio import gather, timeout
from collections.abc import Iterable
from typing import Any

from homeassistant.const import ATTR_ENTITY_ID, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .issues import (
    async_create_matter_on_level_sync_issue,
    async_delete_matter_on_level_sync_issue,
)

_LOGGER = logging.getLogger(__name__)
_RANGE_DATA = "responsive_lighting_matter_ranges"
_RANGE_STORE = "responsive_lighting_matter_ranges_store"
_STORE_DELAY = 0.5
# Reject collapsed scales (for example 250–254) learned from stale On Level vs a
# near-minimum reported brightness. Real compressed floors (≈7%–100%) keep a
# much wider span.
_MIN_CALIBRATED_SPAN = 24


def _valid_calibrated_range(minimum: int, maximum: int) -> bool:
    """Return whether a learned On Level span is usable for mapping."""
    return (
        1 <= minimum < maximum <= 254
        and (maximum - minimum) >= _MIN_CALIBRATED_SPAN
    )


def _calibrated_ranges(hass: HomeAssistant) -> dict[str, tuple[int, int]]:
    """Return per-hass calibrated Matter level ranges."""
    return hass.data.setdefault(_RANGE_DATA, {})


def _drop_invalid_calibrated_range(
    hass: HomeAssistant, entity_id: str
) -> None:
    """Forget a persisted scale that is too narrow to map brightness usefully."""
    ranges = _calibrated_ranges(hass)
    previous = ranges.pop(entity_id, None)
    if previous is None:
        return
    _schedule_persist(hass)
    _LOGGER.debug(
        "Dropped collapsed Matter brightness range for %s: %s",
        entity_id,
        previous,
    )


def _matter_ranges_store(hass: HomeAssistant) -> Store[dict[str, Any]]:
    """Return the persistent store for learned Matter On Level scales."""
    store = hass.data.get(_RANGE_STORE)
    if store is None:
        store = Store(hass, 1, f"{DOMAIN}.matter_ranges", atomic_writes=True)
        hass.data[_RANGE_STORE] = store
    return store


def _serialize_ranges(hass: HomeAssistant) -> dict[str, Any]:
    return {
        "ranges": {
            entity_id: [minimum, maximum]
            for entity_id, (minimum, maximum) in _calibrated_ranges(hass).items()
            if _valid_calibrated_range(minimum, maximum)
        }
    }


def _schedule_persist(hass: HomeAssistant) -> None:
    """Persist calibrated ranges after a short debounce."""
    store = _matter_ranges_store(hass)
    store.async_delay_save(lambda: _serialize_ranges(hass), _STORE_DELAY)


def _parse_stored_ranges(data: dict[str, Any] | None) -> dict[str, tuple[int, int]]:
    ranges: dict[str, tuple[int, int]] = {}
    if not data:
        return ranges
    raw = data.get("ranges", data)
    if not isinstance(raw, dict):
        return ranges
    for entity_id, value in raw.items():
        if not isinstance(entity_id, str) or not entity_id:
            continue
        if isinstance(value, dict):
            pair = (value.get("min"), value.get("max"))
        elif isinstance(value, (list, tuple)) and len(value) == 2:
            pair = (value[0], value[1])
        else:
            continue
        try:
            minimum, maximum = int(pair[0]), int(pair[1])
        except (TypeError, ValueError):
            continue
        if _valid_calibrated_range(minimum, maximum):
            ranges[entity_id] = (minimum, maximum)
    return ranges


async def async_setup_matter_ranges(hass: HomeAssistant) -> None:
    """Load learned Matter On Level scales so they survive restarts."""
    store = _matter_ranges_store(hass)
    loaded = _parse_stored_ranges(await store.async_load())
    ranges = _calibrated_ranges(hass)
    # Prefer already-learned in-memory values if setup races with observation.
    for entity_id, calibrated in loaded.items():
        ranges.setdefault(entity_id, calibrated)
    # Drop collapsed ranges left from earlier builds (and rewrite storage).
    dropped = [
        entity_id
        for entity_id, (minimum, maximum) in list(ranges.items())
        if not _valid_calibrated_range(minimum, maximum)
    ]
    for entity_id in dropped:
        ranges.pop(entity_id, None)
    if dropped:
        _schedule_persist(hass)
    if loaded or dropped:
        _LOGGER.debug(
            "Restored Matter On Level scales for %s light(s)%s",
            len(ranges),
            f" (dropped {len(dropped)} collapsed)" if dropped else "",
        )


async def async_save_matter_ranges(hass: HomeAssistant) -> None:
    """Flush calibrated Matter ranges immediately (tests and shutdown paths)."""
    await _matter_ranges_store(hass).async_save(_serialize_ranges(hass))


def calibrated_range(
    hass: HomeAssistant, entity_id: str
) -> tuple[int, int] | None:
    """Return the persisted calibrated Matter level range for a light, if any."""
    bounds = _calibrated_ranges(hass).get(entity_id)
    if bounds is None:
        return None
    if not _valid_calibrated_range(*bounds):
        _drop_invalid_calibrated_range(hass, entity_id)
        return None
    return bounds


def matter_scale_diagnostics(
    hass: HomeAssistant, entity_id: str
) -> dict[str, Any] | None:
    """Return inspectable Matter On Level scale details for diagnostics.

    Used to debug plain turn-ons that miss the scheduled curve. Shows learned
    min/max when calibration exists. Does **not** read the live Matter node stack;
    those sync calls can stall the Home Assistant event loop and leave Download
    diagnostics spinning forever (see ``matter_calibration_for_lights``).
    """
    registry = er.async_get(hass)
    light = registry.async_get(entity_id)
    if light is None:
        return None
    resolved = _on_level_entity(registry, light)
    if resolved is None:
        return None
    on_level_id, _endpoint_id, _ = resolved
    calibrated = calibrated_range(hass, entity_id)
    if calibrated is None:
        return {
            "on_level_entity": on_level_id,
            "scale": None,
            "cluster_min": None,
            "cluster_max": None,
        }
    minimum, maximum = calibrated
    return {
        "on_level_entity": on_level_id,
        "cluster_min": None,
        "cluster_max": None,
        "calibrated_min": minimum,
        "calibrated_max": maximum,
        "active_min": minimum,
        "active_max": maximum,
        "scale": "calibrated",
    }


def matter_calibration_for_lights(
    hass: HomeAssistant, lights: Iterable[str]
) -> dict[str, object]:
    """Snapshot Matter On Level calibration for the diagnostics download pack.

    Includes learned (persisted) ranges and the current On Level entity state for
    each managed Matter light that has one enabled.

    Does **not** call into the live Matter node / chip stack. Those reads can
    block the Home Assistant event loop (Download diagnostics spins forever).
    Cluster bounds remain available to runtime sync via ``_matter_level_range``.
    """
    registry = er.async_get(hass)
    managed = set(lights)
    fixtures: list[dict[str, object]] = []
    learned: dict[str, list[int]] = {}
    for entity_id in sorted(managed):
        # calibrated_range drops collapsed spans so packs do not advertise them.
        active = calibrated_range(hass, entity_id)
        if active is not None:
            learned[entity_id] = list(active)
        light = registry.async_get(entity_id)
        row: dict[str, object] = {
            "light": entity_id,
            "platform": None if light is None else light.platform,
            "calibrated_range": list(active) if active else None,
            "using_calibration": active is not None,
            "on_level": None,
        }
        if light is None:
            fixtures.append(row)
            continue
        resolved = _on_level_entity(registry, light)
        if resolved is None:
            fixtures.append(row)
            continue
        on_level_id, _endpoint_id, _ = resolved
        state = hass.states.get(on_level_id)
        row.update(
            {
                "on_level": {
                    "entity_id": on_level_id,
                    "state": None if state is None else state.state,
                },
                # Live Matter cluster reads omitted on purpose (see docstring).
                "cluster_range": None,
                "active_range": list(active) if active else None,
            }
        )
        fixtures.append(row)
    return {
        "learned_ranges": learned,
        "fixtures": fixtures,
    }


def _matter_level_range(
    hass: HomeAssistant, light: er.RegistryEntry, endpoint_id: int
) -> tuple[int, int] | None:
    """Read the same device range Home Assistant uses for Matter brightness."""
    if (
        light.device_id is None
        or (device := dr.async_get(hass).async_get(light.device_id)) is None
    ):
        return None

    try:
        # Matter is optional and supplies its own dependencies.
        from chip.clusters import Objects as clusters
        from homeassistant.components.matter.helpers import get_node_from_device_entry

        node = get_node_from_device_entry(hass, device)
    except (ImportError, IndexError, RuntimeError):
        return None
    if node is None or (endpoint := node.endpoints.get(endpoint_id)) is None:
        return None
    if (control := endpoint.get_cluster(clusters.LevelControl)) is None:
        return None
    low, high = control.minLevel or 1, control.maxLevel or 254
    return (low, high) if 1 <= low < high <= 254 else (1, 254)


def _on_level_entity(
    registry: er.EntityRegistry, light: er.RegistryEntry
) -> tuple[str, int, str] | None:
    """Return the Matter on_level entity for a light, if present and enabled."""
    if light.platform != "matter":
        return None
    endpoint, *_ = light.unique_id.rsplit("-", 3)
    endpoint_id = endpoint.rsplit("-", 1)[-1]
    if not endpoint_id.isdecimal():
        return None
    on_level = registry.async_get_entity_id(
        "number", "matter", f"{endpoint}-on_level-8-17"
    )
    if (
        on_level is None
        or (setting := registry.async_get(on_level)) is None
        or setting.disabled
    ):
        return None
    return on_level, int(endpoint_id), endpoint


def _range_for(
    hass: HomeAssistant, light: er.RegistryEntry, endpoint_id: int
) -> tuple[int, int] | None:
    """Return the Matter level range for On Level writes.

    Prefer a learned calibration. Do **not** read the live Matter node /
    chip stack here: those sync attribute lookups can stall the Home Assistant
    event loop for minutes and leave Download diagnostics (and the UI) hung.
    Uncalibrated fixtures use the standard Matter 1–254 span until observation
    learns a tighter range. Collapsed scales are dropped so mapping falls back
    to 1–254.
    """
    calibrated = calibrated_range(hass, light.entity_id)
    if calibrated is not None:
        return calibrated
    return (1, 254)


@callback
def observe_brightness_scale(
    hass: HomeAssistant, entity_id: str, brightness: float
) -> None:
    """Learn Matter level bounds from on_level versus the reported brightness.

    Manufacturer apps sometimes compress the usable range (for example 7%–100%)
    so a 1% command still produces light. Comparing the current On Level with the
    brightness the fixture reports lets later On Level writes use that scale.
    Learned ranges are persisted so silent turn-ons keep the correct scale after
    a restart.
    """
    if not isinstance(brightness, (int, float)) or not 0 < brightness <= 255:
        return
    registry = er.async_get(hass)
    light = registry.async_get(entity_id)
    if light is None:
        return
    resolved = _on_level_entity(registry, light)
    if resolved is None:
        return
    on_level_id, _endpoint_id, _ = resolved
    state = hass.states.get(on_level_id)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return
    try:
        level = int(float(state.state))
    except (TypeError, ValueError):
        return
    # Avoid live Matter node reads (event-loop stalls). Prefer a valid learned
    # scale, otherwise the standard Matter 1–254 span. Learn against the full
    # cluster span so a collapsed prior calibration cannot reinforce itself.
    low, high = 1, 254
    if level < 1 or level > 254:
        return
    expected = round(low + (high - low) * brightness / 255)
    # Ignore samples that already match the cluster mapping; only learn when the
    # fixture's reported brightness disagrees with On Level on the cluster scale.
    if abs(expected - level) <= 1:
        return
    # brightness/255 = (level - min)/(max - min). Anchor max at the cluster high
    # when the sample is below full scale; when the sample is at/near full scale,
    # treat this on_level as the effective maximum.
    if brightness >= 254:
        minimum, maximum = low, max(level, low + 1)
    else:
        maximum = high
        minimum = round(
            (level * 255 - maximum * brightness) / max(1.0, 255 - brightness)
        )
        minimum = min(max(1, minimum), maximum - 1)
        if level > maximum:
            maximum = level
            minimum = min(minimum, maximum - 1)
    if not _valid_calibrated_range(minimum, maximum):
        return
    ranges = _calibrated_ranges(hass)
    previous = ranges.get(entity_id)
    calibrated = (minimum, maximum)
    if previous != calibrated:
        ranges[entity_id] = calibrated
        _schedule_persist(hass)
        _LOGGER.debug(
            "Calibrated Matter brightness range for %s: %s → %s (on_level=%s, brightness=%s)",
            entity_id,
            previous or (low, high),
            calibrated,
            level,
            brightness,
        )


async def _write_on_level(hass: HomeAssistant, entity_id: str, level: int) -> None:
    async with timeout(5):
        await hass.services.async_call(
            "number",
            "set_value",
            {ATTR_ENTITY_ID: entity_id, "value": level},
            blocking=True,
        )


async def async_sync_on_levels(
    hass: HomeAssistant, lights: Iterable[str], brightness_pct: int
) -> None:
    """Sync enabled On level entities for the same Matter endpoints as the lights."""
    if not hass.services.has_service("number", "set_value"):
        return
    registry = er.async_get(hass)
    brightness = round(brightness_pct * 255 / 100)
    writes = {}
    for entity_id in lights:
        light = registry.async_get(entity_id)
        if light is None:
            continue
        resolved = _on_level_entity(registry, light)
        if resolved is None:
            continue
        on_level, endpoint_id, _ = resolved
        state = hass.states.get(on_level)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            continue
        if (level_range := _range_for(hass, light, endpoint_id)) is None:
            continue
        low, high = level_range
        level = round(low + (high - low) * brightness / 255)
        if float(state.state) != level:
            writes[on_level] = level

    results = await gather(
        *(
            _write_on_level(hass, entity_id, level)
            for entity_id, level in writes.items()
        ),
        return_exceptions=True,
    )
    for entity_id, result in zip(writes, results, strict=True):
        if isinstance(result, Exception):
            _LOGGER.warning(
                "Could not sync Matter On level for %s: %s", entity_id, result
            )
            async_create_matter_on_level_sync_issue(
                hass,
                entity_id=entity_id,
                error=str(result) or result.__class__.__name__,
            )
        else:
            async_delete_matter_on_level_sync_issue(hass, entity_id)
