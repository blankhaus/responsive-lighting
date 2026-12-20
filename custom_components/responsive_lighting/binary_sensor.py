"""Legacy binary sensors are removed; policy bits live on Active Event attributes."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .controller import RoomController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Remove retired policy binary sensors without replacing them."""
    registry = er.async_get(hass)
    for key in ("sensor_turn_on", "vacancy_shutoff", "lights_on"):
        if old := registry.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(old)
    async_add_entities([])
