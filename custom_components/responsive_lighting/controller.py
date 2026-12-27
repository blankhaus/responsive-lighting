"""Thin Home Assistant adapter that composes room controller modules."""

from asyncio import CancelledError, Lock, Task
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, time
from math import floor
from typing import Any

from homeassistant.const import (
    EVENT_CALL_SERVICE,
    EVENT_CORE_CONFIG_UPDATE,
    EVENT_HOMEASSISTANT_STARTED,
    STATE_ON,
)
from homeassistant.core import (
    CoreState,
    Event,
    HomeAssistant,
    callback,
)
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.helpers.storage import Store

from . import helpers
from .activity import ActivityTrail, activity_store
from .brightness import absolute_for_room
from .commands import CommandMixin
from .const import (
    DOMAIN,
    DOOR_CLOSED,
    TIMEOUT,
)
from .events import EventsMixin
from .lights import (
    area_light_ids,
    expand_lights,
    is_room_light,
    managed_light_ids,
    scheduled_light_names,
)
from .matter_sync import MatterSyncMixin
from .policy import LightCommand, RoomMemory
from .reconcile import ReconcileMixin
from .schedule import DAY, Settings
from .room_sensors import (
    evaluate_room_flags,
    hold_sensor_ids,
    occupancy_sensor_ids,
    sensor_entries,
)
from .sensor_mode import apply_sensor_mode, configured_sensor
from .shutoff import ShutoffMixin
from .solar import schedule_for_room

# Stable import paths for platforms, diagnostics, and the editor.
__all__ = (
    "RoomController",
    "area_light_ids",
    "expand_lights",
    "is_room_light",
    "managed_light_ids",
    "room_store",
    "schedule_for_room",
    "scheduled_light_names",
)


def room_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the persistent state store for an entry."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}", atomic_writes=True)


class RoomController(
    EventsMixin,
    ShutoffMixin,
    ReconcileMixin,
    MatterSyncMixin,
    CommandMixin,
):
    """Run commands serially and retain manual state outside entity states."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, config: dict[str, Any]
    ) -> None:
        self.hass = hass
        self.config = apply_sensor_mode(dict(config), hass=hass)
        self.settings = Settings.from_config(self.config)
        self.schedule = schedule_for_room(self.hass, self.settings, self.config)
        self.store = room_store(hass, entry_id)
        self.entry_id = entry_id
        self.memory = RoomMemory()
        self.activity = ActivityTrail()
        self.activity.bind_store(activity_store(hass, entry_id))
        self._persisted: dict[str, Any] = {}
        self._pending: dict[str, LightCommand] = {}
        self._recent_commands: dict[str, list[LightCommand]] = {}
        self._explicit: dict[str, tuple[str, float]] = {}
        self._lock = Lock()
        self._closed = False
        self._started = False
        self._hold_cleared_at = 0.0
        self._brightness_resumed_at = 0.0
        self._manual_off_pending = False
        self._counted_active: dict[str, bool] = {}
        self._counted_ready = False
        self._room_light_brightness: int | None = None
        self._remove: list[Callable[[], None]] = []
        self._cancel_start: Callable[[], None] | None = None
        self._untrack: Callable[[], None] | None = None
        self._cancel_deadline: Callable[[], None] | None = None
        self._on_level_task: Task[None] | None = None
        self._listeners: list[Callable[[], None]] = []
        self._watched: set[str] = set()
        self._groups: set[str] = set()
        self.default_lights: set[str] = set()
        self.timeline_lights: dict[tuple[str, ...], set[str]] = {}
        self._selection: tuple[str, ...] | None = None
        self.preview: dict[str, Any] = {}
        self.brightness = self.schedule.brightness(helpers._timestamp())

    @property
    def room_light_brightness_pct(self) -> int | None:
        """Curve percent shown on the room Light while it is on."""
        if self._room_light_brightness is not None and self.memory.dimmed_at:
            return self._room_light_brightness
        return self.brightness

    def _note(self, kind: str, **details: Any) -> None:
        """Record one diagnostics activity event for this room."""
        self.activity.note(
            kind, entry_id=self.entry_id, area=self.config.get("area"), **details
        )

    @property
    def lights(self) -> set[str]:
        """Return all fixtures under control for this room."""
        return self.default_lights.union(*self.timeline_lights.values())

    def _configured_sensor(self) -> str | None:
        """Return the first room sensor, including legacy dual-sensor configs."""
        return configured_sensor(self.config)

    @property
    def sensor_ids(self) -> set[str]:
        """Return every configured room sensor."""
        return {entry["entity_id"] for entry in sensor_entries(self.config)}

    @property
    def activation_sensor(self) -> str | None:
        """Return the sensor used to turn lights on."""
        occupancy = occupancy_sensor_ids(self.hass, sensor_entries(self.config))
        if occupancy:
            return sorted(occupancy)[0]
        return self._configured_sensor() or self.config.get(self.settings.turn_on)

    @property
    def clear_sensor(self) -> str | None:
        """Return the sensor used for vacancy/door shutoff."""
        if sensor := self._configured_sensor():
            return sensor
        key = "door" if self.settings.turn_off == DOOR_CLOSED else "occupancy"
        return self.config.get(key)

    def sensor_readings(self) -> dict[str, tuple[str | None, float | None]]:
        """Return the current state and change time for each room sensor."""
        now = helpers._timestamp()
        active = {
            entry["entity_id"]: entry["active_state"]
            for entry in sensor_entries(self.config)
        }
        readings: dict[str, tuple[str | None, float | None]] = {}
        for entity_id in self.sensor_ids:
            state = self.hass.states.get(entity_id)
            if state is None:
                readings[entity_id] = (None, None)
                continue
            changed = state.last_changed.timestamp()
            if changed > now:
                changed = now
            if (
                state.state != active.get(entity_id)
                and state.attributes.get("vacant_since") is not None
            ):
                vacant = self._vacant_since(state, now)
                if vacant < changed:
                    changed = vacant
            readings[entity_id] = (state.state, changed)
        return readings

    def room_flag_state(self, now: float) -> dict:
        """Return the combined sensor flags for this room."""
        entries = sensor_entries(self.config)
        return evaluate_room_flags(
            entries,
            self.sensor_readings(),
            now,
            visit_active=self.memory.visit_active or self.lights_on,
            hold_ids=hold_sensor_ids(self.hass, entries),
        )

    @property
    def lights_on(self) -> bool:
        """Report whether any managed fixture is on."""
        return any(self.hass.states.is_state(light, STATE_ON) for light in self.lights)

    @property
    def active_hold_until(self) -> float | None:
        """Return the hold deadline only while the hold is active."""
        deadline = self.memory.hold_until
        return deadline if deadline > helpers._timestamp() else None

    async def async_set_manual(
        self, active: bool, parent_id: str | None = None
    ) -> None:
        """Start or clear both manual hold and brightness override together."""
        if not active:
            await self.async_clear_manual(parent_id)
            return
        async with self._lock:
            now = helpers._timestamp()
            if self._closed or not self._started:
                return
            if self.settings.manual_hold > 0:
                self.memory.hold_until = max(
                    self.memory.hold_until, now + self.settings.manual_hold
                )
            # Lock current levels on lit fixtures so schedule ticks do not move them.
            for entity_id in self._lit_fixtures():
                state = self.hass.states.get(entity_id)
                if state is not None and helpers._dimmable(state):
                    self.memory.dimmed_at[entity_id] = now
            try:
                await self._reconcile(now, parent_id)
            finally:
                now = helpers._timestamp()
                self._publish(now)
                if not self._closed:
                    self._arm(now)

    async def async_clear_manual(self, parent_id: str | None = None) -> None:
        """Clear hold and brightness overrides, then resume the schedule."""
        async with self._lock:
            now = helpers._timestamp()
            if self._closed or not self._started:
                return
            hold_active = self.memory.hold_until > now
            had_override = bool(self.memory.dimmed_at)
            if not hold_active and not had_override:
                return
            if hold_active:
                self.memory.hold_until = 0
                self._hold_cleared_at = now
            if had_override:
                self._brightness_resumed_at = now
                self.memory.dimmed_at.clear()
                self._room_light_brightness = None
                self._explicit.clear()
            self._clear_expired(now)
            try:
                await self._reconcile(now, parent_id)
            finally:
                now = helpers._timestamp()
                self._publish(now)
                if not self._closed:
                    self._arm(now)

    async def async_set_manual_hold(
        self, active: bool, parent_id: str | None = None
    ) -> None:
        """Start or clear this room's manual power hold."""
        if not active:
            await self.async_clear_manual_hold(parent_id)
            return
        async with self._lock:
            now = helpers._timestamp()
            if self._closed or not self._started or self.settings.manual_hold <= 0:
                return
            self.memory.hold_until = max(
                self.memory.hold_until, now + self.settings.manual_hold
            )
            try:
                await self._reconcile(now, parent_id)
            finally:
                now = helpers._timestamp()
                self._publish(now)
                if not self._closed:
                    self._arm(now)

    async def async_clear_manual_hold(self, parent_id: str | None = None) -> None:
        """Release this room's manual power hold and resume its normal rules."""
        async with self._lock:
            now = helpers._timestamp()
            if self._closed or not self._started or self.memory.hold_until <= now:
                return
            self.memory.hold_until = 0
            self._hold_cleared_at = now
            try:
                await self._reconcile(now, parent_id)
            finally:
                now = helpers._timestamp()
                self._publish(now)
                if not self._closed:
                    self._arm(now)

    async def async_set_brightness_override(
        self, active: bool, parent_id: str | None = None
    ) -> None:
        """Clear brightness overrides when turned off; turning on is a no-op.

        Overrides start when a fixture's brightness is changed manually. The
        combined Manual switch reflects that state and clears it with hold.
        """
        if active:
            return
        await self.async_resume_scheduled_brightness(parent_id)

    async def async_resume_scheduled_brightness(
        self, parent_id: str | None = None
    ) -> None:
        """Release brightness overrides and adjust the active lights."""
        async with self._lock:
            if self._closed or not self._started:
                return
            now = helpers._timestamp()
            self._brightness_resumed_at = now
            self.memory.dimmed_at.clear()
            self._room_light_brightness = None
            self._explicit.clear()
            self._clear_expired(now)
            try:
                await self._reconcile_brightness(now, self._lit_fixtures(), parent_id)
            finally:
                now = helpers._timestamp()
                self._publish(now)
                if not self._closed:
                    self._arm(now)

    async def async_set_lights(
        self,
        on: bool,
        *,
        brightness_pct: int | None = None,
        transition: float | None = None,
        parent_id: str | None = None,
        lights: set[str] | None = None,
        reason: str | None = None,
    ) -> None:
        """Apply a manual on/off or brightness change from a Light control.

        ``brightness_pct`` is curve-relative (1–100), same as the schedule. Each
        fixture is mapped through its own min/max range when commanded.
        """
        async with self._lock:
            if self._closed or not self._started:
                return
            now = helpers._timestamp()
            self._clear_expired(now)
            if self.settings.manual_hold:
                self.memory.hold_until = max(
                    self.memory.hold_until, now + self.settings.manual_hold
                )
            duration = (
                self.settings.transition
                if transition is None
                else max(0.0, float(transition))
            )
            command_reason = reason or (
                "room_light_turn_on" if on else "room_light_turn_off"
            )
            try:
                if not on:
                    lit = (
                        lights & self._lit_fixtures()
                        if lights is not None
                        else self._lit_fixtures()
                    )
                    remaining = self._lit_fixtures() - lit
                    if lit:
                        await self._command(
                            lit, 0, duration, parent_id, reason=command_reason
                        )
                    if lights is None:
                        self.memory.door_closed_at = None
                        self.memory.timeout_started_at = None
                        self._room_light_brightness = None
                    else:
                        for entity_id in lights:
                            self.memory.dimmed_at.pop(entity_id, None)
                            self._explicit.pop(entity_id, None)
                    # State reports may arrive after the service call. Remember a
                    # full-room turn-off so the latch can wait for those reports.
                    self._manual_off_pending = not remaining
                    self._latch_ignore_sensor_after_manual_off(now)
                    return
                self._manual_off_pending = False
                if self.settings.turn_off == TIMEOUT:
                    self.memory.timeout_started_at = now
                self.memory.visit_active = True
                self._clear_ignore_sensor_latch()
                selected = (
                    lights & self.lights if lights is not None else self._selected(now)
                )
                lit = self._lit_fixtures()
                if brightness_pct is not None:
                    percent: int | None = max(1, min(100, round(brightness_pct)))
                    if lights is None:
                        self._room_light_brightness = percent
                    for entity_id in selected:
                        state = self.hass.states.get(entity_id)
                        if state is not None and helpers._dimmable(state):
                            self.memory.dimmed_at[entity_id] = now
                            self._explicit[entity_id] = parent_id or "", now + 30
                    fade = duration
                else:
                    percent = self.schedule.brightness(now)
                    fade = 0 if not (selected & lit) else duration
                if selected:
                    await self._command(
                        selected,
                        percent,
                        fade,
                        parent_id,
                        reason=command_reason,
                    )
            finally:
                now = helpers._timestamp()
                self._publish(now)
                if not self._closed:
                    self._arm(now)

    async def async_start(self) -> None:
        """Restore state and attach listeners."""
        now = helpers._timestamp()
        self.memory = RoomMemory.restore(await self.store.async_load(), now)
        self._persisted = self.memory.serialize()
        await self.activity.async_load()
        plan = self.schedule.shutoff_plan()
        if self.memory.shutoff_plan is not None and self.memory.shutoff_plan != plan:
            # Editing a schedule should not immediately replay a newly added past event.
            self.memory.last_scheduled_off = now
        self.memory.shutoff_plan = plan
        if self.settings.turn_off != DOOR_CLOSED:
            self.memory.door_closed_at = None
        if self.settings.turn_off != TIMEOUT:
            self.memory.timeout_started_at = None
        self._resolve_fixtures()
        self._remove.extend(
            (
                self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._service_event),
                self.hass.bus.async_listen(
                    EVENT_CORE_CONFIG_UPDATE, self._location_changed
                ),
            )
        )
        self._note(
            "decision",
            action="room_started",
            lights=self.lights,
            shutoff_status=self.shutoff_catchup_status(now),
        )
        if self.hass.state is CoreState.running:
            await self._after_start()
        else:
            self._cancel_start = self.hass.bus.async_listen(
                EVENT_HOMEASSISTANT_STARTED, self._after_start
            )

    async def _after_start(self, _event: Event | None = None) -> None:
        if self._cancel_start:
            self._cancel_start()
            self._cancel_start = None
        if self._closed:
            return
        self._resolve_fixtures()
        self._started = True
        self._note("decision", action="room_running", lights=self.lights)
        await self._process()

    async def async_close(self) -> None:
        """Detach listeners, finish outstanding work and flush storage."""
        self._closed = True
        if self._cancel_start:
            self._cancel_start()
        for remove in self._remove:
            remove()
        if self._untrack:
            self._untrack()
        if self._cancel_deadline:
            self._cancel_deadline()
        if self._on_level_task:
            self._on_level_task.cancel()
            with suppress(CancelledError):
                await self._on_level_task
        async with self._lock:
            if self._persisted:
                await self.store.async_save(self.memory.serialize())
            await self.activity.async_save()

    @callback
    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Subscribe the schedule sensor to state changes."""
        self._listeners.append(listener)

        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    def _resolve_fixtures(self) -> None:
        previous = self.default_lights, self.timeline_lights
        self.default_lights, self._groups = expand_lights(
            self.hass, managed_light_ids(self.hass, self.config)
        )
        self.timeline_lights = {}
        for selection in {
            change.lights for change in self.schedule.changes if change.lights
        }:
            fixtures, groups = expand_lights(self.hass, set(selection))
            self.timeline_lights[selection] = fixtures
            self._groups.update(groups)
        if previous != (self.default_lights, self.timeline_lights):
            self.preview = {}
        watched = self.lights | self._groups
        watched.update(self.sensor_ids)
        if watched == self._watched:
            return
        self._watched = watched
        if self._untrack:
            self._untrack()
        self._untrack = async_track_state_change_event(
            self.hass, watched, self._state_event
        )

    async def _location_changed(self, _event: Event) -> None:
        async with self._lock:
            if self._closed:
                return
            self.schedule = schedule_for_room(self.hass, self.settings, self.config)
            self.preview = {}
            if self._started:
                now = helpers._timestamp()
                await self._reconcile(now)
                self._publish(now)
                self._arm(now)

    def _publish(self, now: float) -> None:
        memory = self.memory.serialize()
        if memory != self._persisted:
            self.store.async_delay_save(self.memory.serialize, 0.5)
            self._persisted = memory
        # Room Light / brightness sensor report curve %, not per-fixture mapped levels.
        self.brightness = absolute_for_room(self.config, self.schedule.brightness(now))
        if not self.memory.dimmed_at:
            self._room_light_brightness = None
        day = self.schedule.local(now).date()
        if self.preview.get("date") != day.isoformat():
            self.preview = self.schedule.preview(
                day, lambda lights: scheduled_light_names(self.hass, lights)
            )
        for callback_fn in self._listeners:
            callback_fn()

    def _arm(self, now: float) -> None:
        if self._cancel_deadline:
            self._cancel_deadline()
        wall_date = self.schedule.local(now).date()
        candidates = [
            (floor(now / 60) + 1) * 60,
            *self.schedule.day_edges(wall_date),
            self.schedule.clock(wall_date + DAY, time.min),
            self.memory.hold_until,
            self.memory.ignore_sensor_until,
        ]
        flag_state = self.room_flag_state(now)
        if (flag_at := flag_state.get("next_change")) is not None:
            candidates.append(flag_at)
        if (off_at := self._off_deadline(now)) is not None and self._lit_fixtures():
            candidates.append(off_at)
        when = datetime.fromtimestamp(min(t for t in candidates if t > now), UTC)
        self._cancel_deadline = async_track_point_in_utc_time(
            self.hass, self._deadline, when
        )

    @callback
    def _deadline(self, _when: datetime) -> None:
        self._cancel_deadline = None
        if not self._closed:
            self.hass.async_create_task(self._process())
