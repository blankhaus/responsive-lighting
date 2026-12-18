"""Toggle controls for a Responsive Lighting room."""

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.switch import SwitchEntity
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
            ManualHoldSwitch(entry, area),
            ManualBrightnessOverrideSwitch(entry, area),
        ]
    )


class ManualHoldSwitch(RoomEntity, SwitchEntity):
    """Show and control the room's manual power hold."""

    _attr_icon = "mdi:timer-pause-outline"

    def __init__(
        self, entry: ConfigEntry[RoomController], area: ar.AreaEntry | None
    ) -> None:
        super().__init__(entry, area, "manual_hold", "switch")

    @property
    def is_on(self) -> bool:
        return self._room.active_hold_until is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        deadline = self._room.active_hold_until
        return {
            "hold_until": datetime.fromtimestamp(deadline, UTC).isoformat()
            if deadline is not None
            else None,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_manual_hold(True, parent_id)

    async def async_turn_off(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_manual_hold(False, parent_id)


class ManualBrightnessOverrideSwitch(RoomEntity, SwitchEntity):
    """Show manual brightness overrides and clear them when turned off."""

    _attr_icon = "mdi:brightness-auto"

    def __init__(
        self, entry: ConfigEntry[RoomController], area: ar.AreaEntry | None
    ) -> None:
        super().__init__(entry, area, "manual_brightness_override", "switch")

    @property
    def is_on(self) -> bool:
        return bool(self._room.memory.dimmed_at)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"lights": sorted(self._room.memory.dimmed_at)}

    async def async_turn_on(self, **kwargs: Any) -> None:
        # Overrides start from manual brightness changes, not this switch.
        return

    async def async_turn_off(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_brightness_override(False, parent_id)
