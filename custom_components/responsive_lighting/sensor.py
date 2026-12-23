"""Read-only schedule entities for each configured room."""

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SHUTOFF_CATCHUP_PENDING
from .controller import RoomController
from .entity import RoomEntity
from .on_level import matter_scale_diagnostics


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Publish Active Event and Next Event; remove legacy brightness sensors."""
    registry = er.async_get(hass)
    for key in ("brightness", "schedule"):
        if old := registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(old)
    for legacy in ("active_schedule_point", "next_schedule_event"):
        if old := registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{legacy}"
        ):
            registry.async_remove(old)
    for entity in list(registry.entities.values()):
        if (
            entity.config_entry_id == entry.entry_id
            and entity.domain == "sensor"
            and entity.unique_id.startswith(f"{entry.entry_id}_mapped_brightness_")
        ):
            registry.async_remove(entity.entity_id)

    room = entry.runtime_data
    area = ar.async_get(hass).async_get_area(room.config["area"])
    async_add_entities(
        [
            RoomScheduleStatus(
                entry,
                area,
                "active_event",
                # Keep the prior unique_id so the entity id survives the rename.
                old_unique_key="active_scheduled_point",
            ),
            RoomScheduleStatus(
                entry,
                area,
                "next_event",
                SensorDeviceClass.TIMESTAMP,
                old_unique_key="next_scheduled_event",
            ),
        ]
    )


class RoomScheduleStatus(RoomEntity, SensorEntity):
    """Expose the active event name or next event timestamp."""

    _unrecorded_attributes = frozenset({"schedule", "matter_on_level_scales"})

    def __init__(
        self,
        entry: ConfigEntry[RoomController],
        area: ar.AreaEntry | None,
        key: str,
        device_class: SensorDeviceClass | None = None,
        *,
        old_unique_key: str | None = None,
    ) -> None:
        super().__init__(entry, area, key, "sensor", old_unique_key=old_unique_key)
        self._attr_device_class = device_class
        self._key = key

    def _next_event(self) -> tuple[datetime | None, str | None]:
        stamp, label = self._room.schedule.next_change(dt_util.utcnow().timestamp())
        return datetime.fromtimestamp(stamp, UTC) if stamp is not None else None, label

    @property
    def native_value(self) -> datetime | str | None:
        if self._key == "next_event":
            return self._next_event()[0]
        return self._room.schedule.active_change(dt_util.utcnow().timestamp())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        now = dt_util.utcnow().timestamp()
        if self._key == "next_event":
            return {"event": self._next_event()[1]}
        memory = self._room.memory
        hold_until = self._room.active_hold_until
        due = self._room.schedule.scheduled_shutoff(now)
        last = memory.last_scheduled_off
        status = self._room.shutoff_catchup_status(now)
        matter_scales = {
            entity_id: scale
            for entity_id in sorted(self._room.lights)
            if (scale := matter_scale_diagnostics(self._room.hass, entity_id))
        }
        return {
            "responsive_lighting": True,
            "room": self._room.config["area"],
            "room_name": self._room_name,
            "brightness": self._room.brightness,
            "sensor_turn_on": self._room.schedule.sensor_turn_on_allowed(now)
            and not (
                memory.ignore_sensor_until and memory.ignore_sensor_until > now
            ),
            "vacancy_shutoff": self._room.sensor_clear_off_allowed(now),
            "turn_on_rule": self._room.settings.turn_on,
            "turn_off_rule": self._room.settings.turn_off,
            "manual_hold_until": datetime.fromtimestamp(hold_until, UTC).isoformat()
            if hold_until is not None
            else None,
            "ignore_sensor_until": datetime.fromtimestamp(
                memory.ignore_sensor_until, UTC
            ).isoformat()
            if memory.ignore_sensor_until > now
            else None,
            "manual_brightness_lights": sorted(memory.dimmed_at),
            "scheduled_turn_off_status": status,
            "scheduled_turn_off_due": datetime.fromtimestamp(due, UTC).isoformat()
            if due is not None
            else None,
            "scheduled_turn_off_last": datetime.fromtimestamp(last, UTC).isoformat()
            if last
            else None,
            "scheduled_turn_off_waiting_for": sorted(
                self._room.unavailable_fixtures()
            )
            if status == SHUTOFF_CATCHUP_PENDING
            else [],
            "matter_on_level_scales": matter_scales,
            "schedule": self._room.preview,
        }
