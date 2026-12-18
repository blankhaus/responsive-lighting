"""Room-level Light control for Responsive Lighting."""

from __future__ import annotations

from typing import Any, ClassVar

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_BRIGHTNESS_PCT,
    ATTR_TRANSITION,
    ColorMode,
    LightEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .controller import RoomController
from .entity import RoomEntity


def _curve_percent_from_ha(**kwargs: Any) -> int | None:
    """Map a Home Assistant turn_on brightness to a 1–100 curve percent."""
    if ATTR_BRIGHTNESS_PCT in kwargs and kwargs[ATTR_BRIGHTNESS_PCT] is not None:
        return max(1, min(100, round(float(kwargs[ATTR_BRIGHTNESS_PCT]))))
    if ATTR_BRIGHTNESS in kwargs and kwargs[ATTR_BRIGHTNESS] is not None:
        return max(1, min(100, round(int(kwargs[ATTR_BRIGHTNESS]) * 100 / 255)))
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Replace the former Lights On binary sensor with a Light control."""
    registry = er.async_get(hass)
    if old := registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_lights_on"
    ):
        registry.async_remove(old)
    area = ar.async_get(hass).async_get_area(entry.runtime_data.config["area"])
    async_add_entities([RoomLight(entry, area)])


class RoomLight(RoomEntity, LightEntity):
    """Expose the room's managed lights as one brightness Light control.

    Brightness is the curve-relative percent (1–100) shown as a normal Home
    Assistant light level; each fixture is mapped through its own min/max.
    """

    _attr_supported_color_modes: ClassVar[set[ColorMode]] = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_icon = "mdi:lightbulb-group"

    def __init__(
        self, entry: ConfigEntry[RoomController], area: ar.AreaEntry | None
    ) -> None:
        super().__init__(entry, area, "light", "light")

    @property
    def is_on(self) -> bool:
        return self._room.lights_on

    @property
    def brightness(self) -> int | None:
        if not self.is_on:
            return None
        percent = self._room.room_light_brightness_pct
        if percent is None:
            return None
        return max(1, min(255, round(percent * 255 / 100)))

    async def async_turn_on(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_lights(
            True,
            brightness_pct=_curve_percent_from_ha(**kwargs),
            transition=kwargs.get(ATTR_TRANSITION),
            parent_id=parent_id,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_lights(
            False,
            transition=kwargs.get(ATTR_TRANSITION),
            parent_id=parent_id,
        )
