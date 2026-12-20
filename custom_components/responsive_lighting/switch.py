"""Toggle controls for a Responsive Lighting room."""

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .controller import RoomController
from .entity import RoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Publish the combined Manual switch; remove legacy hold/override switches."""
    registry = er.async_get(hass)
    for key in ("manual_hold", "manual_brightness_override"):
        if old := registry.async_get_entity_id(
            "switch", DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(old)
    area = ar.async_get(hass).async_get_area(entry.runtime_data.config["area"])
    async_add_entities([ManualSwitch(entry, area)])


class ManualSwitch(RoomEntity, SwitchEntity):
    """Show and clear manual hold and brightness overrides together."""

    _attr_icon = "mdi:hand-back-right-outline"

    def __init__(
        self, entry: ConfigEntry[RoomController], area: ar.AreaEntry | None
    ) -> None:
        super().__init__(entry, area, "manual", "switch")

    @property
    def is_on(self) -> bool:
        return (
            self._room.active_hold_until is not None
            or bool(self._room.memory.dimmed_at)
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        deadline = self._room.active_hold_until
        hold_active = deadline is not None
        brightness_active = bool(self._room.memory.dimmed_at)
        if hold_active and brightness_active:
            mode = "both"
        elif hold_active:
            mode = "hold"
        elif brightness_active:
            mode = "brightness"
        else:
            mode = None
        return {
            "mode": mode,
            "hold_active": hold_active,
            "hold_until": datetime.fromtimestamp(deadline, UTC).isoformat()
            if deadline is not None
            else None,
            "brightness_override": brightness_active,
            "brightness_override_lights": sorted(self._room.memory.dimmed_at),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_manual(True, parent_id)

    async def async_turn_off(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_manual(False, parent_id)
