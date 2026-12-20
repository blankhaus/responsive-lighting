"""Room-level and per-fixture Light controls for Responsive Lighting."""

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
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from .brightness import relative_from_absolute
from .const import DOMAIN
from .controller import RoomController
from .entity import RoomEntity
from .helpers import _brightness, _dimmable


def _curve_percent_from_ha(**kwargs: Any) -> int | None:
    """Map a Home Assistant turn_on brightness to a 1–100 curve percent."""
    if ATTR_BRIGHTNESS_PCT in kwargs and kwargs[ATTR_BRIGHTNESS_PCT] is not None:
        return max(1, min(100, round(float(kwargs[ATTR_BRIGHTNESS_PCT]))))
    if ATTR_BRIGHTNESS in kwargs and kwargs[ATTR_BRIGHTNESS] is not None:
        return max(1, min(100, round(int(kwargs[ATTR_BRIGHTNESS]) * 100 / 255)))
    return None


def _light_label(hass: HomeAssistant, entity_id: str) -> str:
    registry = er.async_get(hass)
    if entry := registry.async_get(entity_id):
        if entry.name:
            return entry.name
        if entry.original_name:
            return entry.original_name
    state = hass.states.get(entity_id)
    if state and state.name:
        return state.name
    return entity_id.removeprefix("light.").replace("_", " ").title()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Publish the room Light plus diagnostic fixture Lights."""
    registry = er.async_get(hass)
    if old := registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_lights_on"
    ):
        registry.async_remove(old)
    room = entry.runtime_data
    area = ar.async_get(hass).async_get_area(room.config["area"])
    entities: list[LightEntity] = [RoomLight(entry, area)]
    entities.extend(
        FixtureLight(entry, area, entity_id)
        for entity_id in sorted(room.default_lights)
    )
    async_add_entities(entities)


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


class FixtureLight(RoomEntity, LightEntity):
    """Diagnostic Light control for one configured room fixture.

    Brightness is curve-relative (1–100), mapped through that fixture's range.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_supported_color_modes: ClassVar[set[ColorMode]] = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_icon = "mdi:lightbulb-outline"
    _attr_translation_key = None

    def __init__(
        self,
        entry: ConfigEntry[RoomController],
        area: ar.AreaEntry | None,
        light_entity_id: str,
    ) -> None:
        slug = slugify(light_entity_id.removeprefix("light."))
        super().__init__(entry, area, f"fixture_{slug}", "light")
        self._light_entity_id = light_entity_id
        label = _light_label(entry.runtime_data.hass, light_entity_id)
        self._attr_name = label
        self._attr_unique_id = f"{entry.entry_id}_fixture_{light_entity_id}"

    @property
    def available(self) -> bool:
        return self._light_entity_id in self._room.default_lights

    @property
    def is_on(self) -> bool:
        return self._room.hass.states.is_state(self._light_entity_id, STATE_ON)

    @property
    def brightness(self) -> int | None:
        if not self.is_on:
            return None
        state = self._room.hass.states.get(self._light_entity_id)
        if state is None or not _dimmable(state):
            return None
        raw = _brightness(state)
        if raw is None:
            return None
        absolute = max(1, min(100, round(raw * 100 / 255)))
        percent = relative_from_absolute(
            self._room.config, self._light_entity_id, absolute
        )
        return max(1, min(255, round(percent * 255 / 100)))

    async def async_turn_on(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_lights(
            True,
            brightness_pct=_curve_percent_from_ha(**kwargs),
            transition=kwargs.get(ATTR_TRANSITION),
            parent_id=parent_id,
            lights={self._light_entity_id},
            reason="fixture_light_turn_on",
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        parent_id = self._context.id if self._context else None
        await self._room.async_set_lights(
            False,
            transition=kwargs.get(ATTR_TRANSITION),
            parent_id=parent_id,
            lights={self._light_entity_id},
            reason="fixture_light_turn_off",
        )
