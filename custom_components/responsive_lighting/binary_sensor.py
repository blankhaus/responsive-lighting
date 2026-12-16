"""Power permissions and overrides for use in Home Assistant automations."""

from collections.abc import Callable

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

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
            RoomPolicySensor(
                entry,
                area,
                "sensor_turn_on",
                lambda room, now: room.schedule.sensor_turn_on_allowed(now),
            ),
            RoomPolicySensor(
                entry,
                area,
                "vacancy_shutoff",
                RoomController.sensor_clear_off_allowed,
            ),
            RoomPolicySensor(
                entry,
                area,
                "manual_hold",
                lambda room, now: room.memory.hold_until > now,
            ),
            RoomPolicySensor(
                entry,
                area,
                "manual_brightness_override",
                lambda room, now: bool(room.memory.dimmed_at),
            ),
        ]
    )


class RoomPolicySensor(RoomEntity, BinarySensorEntity):
    """Expose one room state or policy as a boolean."""

    def __init__(
        self, entry, area, key, get_value: Callable[[RoomController, float], bool]
    ) -> None:
        super().__init__(entry, area, key, "binary_sensor")
        self._get_value = get_value

    @property
    def is_on(self) -> bool:
        return self._get_value(self._room, dt_util.utcnow().timestamp())
