"""Shared Home Assistant entity behavior for a lighting room."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util import slugify

from .const import DOMAIN, NAME
from .controller import RoomController


@callback
def async_register_room_device(
    hass: HomeAssistant,
    entry: ConfigEntry,
    area_id: str | None,
) -> None:
    """Create the virtual room device and assign it by stable area_id.

    Prefer an explicit registry area_id over DeviceInfo.suggested_area so
    area renames stay linked and we avoid soft name matching ahead of HA
    removing suggested_area reads toward 2027.12.
    """
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=NAME,
        manufacturer="Blankhaus Ltd.",
        model="Virtual Device",
    )
    if isinstance(area_id, str) and device.area_id != area_id:
        registry.async_update_device(device.id, area_id=area_id)


class RoomEntity(Entity):
    """Attach each entity to the same virtual device in the room's area."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        entry: ConfigEntry[RoomController],
        area: ar.AreaEntry | None,
        key: str,
        domain: str,
        *,
        old_unique_key: str | None = None,
    ) -> None:
        self._room = entry.runtime_data
        self._room_name = area.name if area else entry.title
        self._attr_unique_id = f"{entry.entry_id}_{old_unique_key or key}"
        self._attr_translation_key = key
        object_id = slugify(f"{self._room_name} {NAME} {key}")
        self.entity_id = f"{domain}.{object_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer="Blankhaus Ltd.",
            model="Virtual Device",
        )

    async def async_added_to_hass(self) -> None:
        """Observe changes from the room controller."""
        await super().async_added_to_hass()
        self.async_on_remove(self._room.subscribe(self.async_write_ha_state))
