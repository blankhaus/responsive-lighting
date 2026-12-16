"""Responsive Lighting by Blankhaus Ltd."""

import logging

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .activity import activity_store
from .const import DOMAIN, PLATFORMS
from .controller import RoomController, room_store
from .editor import (
    GLOBAL_ID,
    effective_config,
    global_config,
    ws_settings_preview,
)
from .entity import async_register_room_device
from .frontend_assets import async_register_frontend_assets
from .issues import (
    async_create_missing_curve_preset_issue,
    async_delete_missing_curve_preset_issue,
)
from .log_buffer import async_setup_log_buffer
from .on_level import async_setup_matter_ranges

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Make the optional schedule card available on a standard HA frontend."""
    async_setup_log_buffer(hass)
    await async_setup_matter_ranges(hass)
    websocket_api.async_register_command(hass, ws_settings_preview)
    if "frontend" in hass.config.components:
        await async_register_frontend_assets(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry[RoomController]
) -> bool:
    """Create the room engine and its schedule sensor."""
    if entry.unique_id == GLOBAL_ID:
        if entry.title != "Global Settings":
            hass.config_entries.async_update_entry(entry, title="Global Settings")
        entry.async_on_unload(entry.add_update_listener(_reload_inheriting_rooms))
        hass.async_create_task(_reload_inheriting_rooms(hass, entry))
        return True
    config = effective_config(
        global_config(hass), dict(entry.data) | dict(entry.options)
    )
    if not isinstance(config.get("triggers"), list) or not config["triggers"]:
        _LOGGER.error(
            "Room %s has no curve preset. Choose a preset in Room Settings.",
            entry.title,
        )
        async_create_missing_curve_preset_issue(
            hass, entry_id=entry.entry_id, room_name=entry.title
        )
        return False
    async_delete_missing_curve_preset_issue(hass, entry.entry_id)
    controller = RoomController(hass, entry.entry_id, config)
    entry.runtime_data = controller
    try:
        await controller.async_start()
        async_register_room_device(hass, entry, config.get("area"))
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await controller.async_close()
        raise
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ConfigEntry[RoomController]
) -> bool:
    """Unload entities and detach room listeners."""
    if entry.unique_id == GLOBAL_ID:
        return True
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_close()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove saved manual state when the room entry is deleted."""
    if entry.unique_id == GLOBAL_ID:
        await _reload_inheriting_rooms(hass, entry)
    else:
        await room_store(hass, entry.entry_id).async_remove()
        await activity_store(hass, entry.entry_id).async_remove()


async def _reload_inheriting_rooms(hass, updated_entry):
    """Reapply changed global defaults and curve presets to loaded rooms."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry is updated_entry or entry.state != ConfigEntryState.LOADED:
            continue
        if entry.unique_id == GLOBAL_ID:
            continue
        await hass.config_entries.async_reload(entry.entry_id)
