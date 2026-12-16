"""Read-only schedule entity for each configured room."""

from datetime import UTC, datetime
from math import isfinite
from typing import Any, ClassVar

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .brightness import absolute_for_light, light_range
from .const import SHUTOFF_CATCHUP_PENDING, SHUTOFF_CATCHUP_STATES
from .controller import RoomController
from .entity import RoomEntity
from .on_level import matter_scale_diagnostics


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RoomController],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Publish a schedule sensor without user-created helpers."""
    room = entry.runtime_data
    area = ar.async_get(hass).async_get_area(room.config["area"])
    entities: list[SensorEntity] = [
        RoomScheduleSensor(entry, area),
        RoomScheduleStatus(
            entry,
            area,
            "active_scheduled_point",
            old_unique_key="active_schedule_point",
        ),
        RoomScheduleStatus(
            entry,
            area,
            "next_scheduled_event",
            SensorDeviceClass.TIMESTAMP,
            old_unique_key="next_schedule_event",
        ),
        RoomScheduleStatus(
            entry, area, "manual_hold_until", SensorDeviceClass.TIMESTAMP
        ),
        ShutoffCatchupSensor(entry, area),
    ]
    entities.extend(
        LightMappedBrightnessSensor(entry, area, entity_id)
        for entity_id in sorted(room.lights)
    )
    async_add_entities(entities)


class RoomScheduleSensor(RoomEntity, SensorEntity):
    """Expose the current target and a preview of the room's policy."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:lightbulb"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"schedule", "matter_on_level_scales"})

    def __init__(
        self, entry: ConfigEntry[RoomController], area: ar.AreaEntry | None
    ) -> None:
        super().__init__(entry, area, "brightness", "sensor", old_unique_key="schedule")

    @property
    def native_value(self) -> int | None:
        """Return the current brightness target, including while lights are off."""
        return self._room.brightness

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return state useful for diagnostics and schedule previews."""
        memory = self._room.memory
        hold_until = self._room.active_hold_until
        matter_scales = {
            entity_id: scale
            for entity_id in sorted(self._room.lights)
            if (scale := matter_scale_diagnostics(self._room.hass, entity_id))
        }
        return {
            "responsive_lighting": True,
            "room": self._room.config["area"],
            "room_name": self._room_name,
            "turn_on_rule": self._room.settings.turn_on,
            "turn_off_rule": self._room.settings.turn_off,
            "manual_hold_until": datetime.fromtimestamp(hold_until, UTC).isoformat()
            if hold_until is not None
            else None,
            "manual_brightness_lights": sorted(memory.dimmed_at),
            "matter_on_level_scales": matter_scales,
            "schedule": self._room.preview,
        }


class RoomScheduleStatus(RoomEntity, SensorEntity):
    """Expose a scheduled marker or timestamp on the room's device."""

    def __init__(
        self,
        entry,
        area,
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
        if self._key == "manual_hold_until":
            deadline = self._room.active_hold_until
            return (
                datetime.fromtimestamp(deadline, UTC) if deadline is not None else None
            )
        if self._key == "next_scheduled_event":
            return self._next_event()[0]
        return self._room.schedule.active_change(dt_util.utcnow().timestamp())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self._key == "next_scheduled_event":
            return {"event": self._next_event()[1]}
        return None


class ShutoffCatchupSensor(RoomEntity, SensorEntity):
    """Expose bedtime/scheduled shutoff catch-up after restarts."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = list(SHUTOFF_CATCHUP_STATES)
    _attr_icon = "mdi:weather-night"

    def __init__(
        self, entry: ConfigEntry[RoomController], area: ar.AreaEntry | None
    ) -> None:
        super().__init__(entry, area, "shutoff_catchup", "sensor")

    @property
    def native_value(self) -> str:
        return self._room.shutoff_catchup_status()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        now = dt_util.utcnow().timestamp()
        due = self._room.schedule.scheduled_shutoff(now)
        last = self._room.memory.last_scheduled_off
        waiting = sorted(self._room.unavailable_fixtures())
        return {
            "due": datetime.fromtimestamp(due, UTC).isoformat()
            if due is not None
            else None,
            "last_scheduled_off": datetime.fromtimestamp(last, UTC).isoformat()
            if last
            else None,
            "waiting_for": waiting
            if self.native_value == SHUTOFF_CATCHUP_PENDING
            else [],
        }


class LightMappedBrightnessSensor(RoomEntity, SensorEntity):
    """Diagnostic brightness for one managed fixture."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:lightbulb-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = None
    _unrecorded_attributes = frozenset(
        {
            "matter_on_level_scale",
            "matter_on_level_entity",
            "matter_on_level_min",
            "matter_on_level_max",
            "matter_cluster_min",
            "matter_cluster_max",
            "matter_calibrated_min",
            "matter_calibrated_max",
        }
    )

    def __init__(
        self,
        entry: ConfigEntry[RoomController],
        area: ar.AreaEntry | None,
        light_entity_id: str,
    ) -> None:
        slug = slugify(light_entity_id.removeprefix("light."))
        super().__init__(entry, area, f"mapped_brightness_{slug}", "sensor")
        self._light_entity_id = light_entity_id
        self._attr_name = f"{self._light_label()} Brightness"
        self._attr_unique_id = f"{entry.entry_id}_mapped_brightness_{light_entity_id}"

    def _light_label(self) -> str:
        registry = er.async_get(self._room.hass)
        if entry := registry.async_get(self._light_entity_id):
            if entry.name:
                return entry.name
            if entry.original_name:
                return entry.original_name
        state = self._room.hass.states.get(self._light_entity_id)
        if state and state.name:
            return state.name
        return self._light_entity_id.removeprefix("light.").replace("_", " ").title()

    def _reported_percent(self) -> int | None:
        state = self._room.hass.states.get(self._light_entity_id)
        if state is None or state.state != STATE_ON:
            return None
        raw = state.attributes.get("brightness")
        if not isinstance(raw, (int, float)) or not isfinite(raw):
            return None
        return max(1, min(100, round(raw * 100 / 255)))

    @property
    def available(self) -> bool:
        return self._light_entity_id in self._room.lights

    def _mapped_percent(self) -> int | None:
        relative = self._room.schedule.brightness(dt_util.utcnow().timestamp())
        if relative is None:
            return None
        return absolute_for_light(self._room.config, self._light_entity_id, relative)

    @property
    def native_value(self) -> int | None:
        """Prefer the device-reported level; otherwise the mapped curve target."""
        if (reported := self._reported_percent()) is not None:
            return reported
        return self._mapped_percent()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        relative = self._room.schedule.brightness(dt_util.utcnow().timestamp())
        low, high = light_range(self._room.config, self._light_entity_id)
        attributes: dict[str, Any] = {
            "light": self._light_entity_id,
            "curve_brightness": relative,
            "mapped_brightness": self._mapped_percent(),
            "reported_brightness": self._reported_percent(),
            "brightness_min": low,
            "brightness_max": high,
        }
        # Surface Matter On Level calibration so missed turn-on curves are
        # debuggable without digging through debug logs or hass.data.
        if scale := matter_scale_diagnostics(
            self._room.hass, self._light_entity_id
        ):
            attributes["matter_on_level_scale"] = scale["scale"]
            attributes["matter_on_level_entity"] = scale.get("on_level_entity")
            attributes["matter_on_level_min"] = scale.get("active_min")
            attributes["matter_on_level_max"] = scale.get("active_max")
            attributes["matter_cluster_min"] = scale.get("cluster_min")
            attributes["matter_cluster_max"] = scale.get("cluster_max")
            attributes["matter_calibrated_min"] = scale.get("calibrated_min")
            attributes["matter_calibrated_max"] = scale.get("calibrated_max")
        return attributes
