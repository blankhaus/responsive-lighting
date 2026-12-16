"""One-time controls for a Responsive Lighting room."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controller import RoomController
from .entity import RoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    area = ar.async_get(hass).async_get_area(entry.runtime_data.config["area"])
    async_add_entities(
        [
            ClearManualHoldButton(entry, area, "clear_manual_hold", "button"),
            ResumeScheduledBrightnessButton(
                entry, area, "resume_scheduled_brightness", "button"
            ),
        ]
    )


class ClearManualHoldButton(RoomEntity, ButtonEntity):
    """Release the room's manual power hold."""

    _attr_icon = "mdi:timer-off-outline"

    async def async_press(self) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_clear_manual_hold(parent_id)


class ResumeScheduledBrightnessButton(RoomEntity, ButtonEntity):
    """Clear the room's manual brightness overrides."""

    _attr_icon = "mdi:brightness-auto"

    async def async_press(self) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_resume_scheduled_brightness(parent_id)
