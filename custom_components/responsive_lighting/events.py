"""Home Assistant state and service event handling for a room controller."""

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import Event, EventStateChangedData, State, callback
from homeassistant.helpers.target import (
    TargetSelection,
    async_extract_referenced_entity_ids,
)

from . import helpers
from .const import DOOR_CLOSED, TIMEOUT
from .lights import expand_lights
from .on_level import observe_brightness_scale
from .policy import LightReport

_LEVEL_ARGUMENTS = {
    "brightness",
    "brightness_pct",
    "brightness_step",
    "brightness_step_pct",
    "profile",
}


class EventsMixin:
    """Attribute light/sensor changes and apply occupancy turn-on rules."""

    @callback
    def _state_event(self, event: Event[EventStateChangedData]) -> None:
        if self._started and not self._closed:
            self.hass.async_create_task(self._process(event))

    @callback
    def _service_event(self, event: Event) -> None:
        if self._closed or not self._started or event.context.user_id is None:
            return
        if (
            event.data.get("domain") != "light"
            or event.data.get("service") != "turn_on"
        ):
            return
        data = event.data.get("service_data", {})
        if _LEVEL_ARGUMENTS.intersection(data):
            self.hass.async_create_task(self._explicit_brightness(event))

    async def _explicit_brightness(self, event: Event) -> None:
        async with self._lock:
            now = event.time_fired.timestamp()
            if self._closed or now < self._brightness_resumed_at:
                return
            target = TargetSelection(event.data["service_data"])
            refs = async_extract_referenced_entity_ids(self.hass, target)
            selected, _ = expand_lights(
                self.hass, refs.referenced | refs.indirectly_referenced
            )
            if "all" in target.entity_ids:
                selected = self.lights
            if target.exclude:
                refs = async_extract_referenced_entity_ids(self.hass, target.exclude)
                excluded, _ = expand_lights(
                    self.hass, refs.referenced | refs.indirectly_referenced
                )
                selected -= excluded
            noted = []
            for entity_id in self.lights & selected:
                if (state := self.hass.states.get(entity_id)) and helpers._dimmable(
                    state
                ):
                    self._explicit[entity_id] = event.context.id, now + 30
                    self.memory.dimmed_at[entity_id] = now
                    noted.append(entity_id)
            if noted:
                self._note(
                    "manual_brightness_override",
                    lights=noted,
                    context_id=event.context.id,
                    user_id=event.context.user_id,
                )
            self._publish(helpers._timestamp())

    async def _process(self, event: Event[EventStateChangedData] | None = None) -> None:
        async with self._lock:
            if self._closed:
                return
            now = helpers._timestamp()
            if event is None:
                await self._apply_sensor_turn_on(now, None)
            else:
                entity_id = event.data["entity_id"]
                old, new = event.data["old_state"], event.data["new_state"]
                if entity_id in self._groups:
                    self._resolve_fixtures()
                    await self._reconcile(now)
                elif entity_id in self.lights:
                    if (
                        old
                        and new
                        and old.state in (STATE_ON, STATE_OFF)
                        and new.state in (STATE_ON, STATE_OFF)
                    ):
                        await self._light_report(now, old, new)
                    elif new and new.state in (STATE_ON, STATE_OFF):
                        await self._reconcile(now)
                elif new and entity_id in self.sensor_ids:
                    await self._sensor_report(now, entity_id, old, new)
            self._publish(now)
            self._arm(now)

    def _clear_expired(self, now: float) -> None:
        """Drop overrides for lights that are off; schedule moves do not clear them.

        A hand-set brightness sticks while the room would stay lit under inactivity
        rules. It clears when vacancy/timeout (or the user) turns the light off, or
        when Manual is cleared — not when the next schedule event arrives.
        """
        fixtures = self.lights
        self._explicit = {
            key: value for key, value in self._explicit.items() if value[1] >= now
        }
        self.memory.dimmed_at = {
            entity_id: since
            for entity_id, since in self.memory.dimmed_at.items()
            if entity_id in fixtures
            and (
                (state := self.hass.states.get(entity_id)) is None
                or state.state != STATE_OFF
                # A user can set brightness while turning on a fixture that's still reporting off.
                or (
                    entity_id in self._explicit
                    and state.last_changed.timestamp() < since
                )
            )
        }
        self._pending = {
            key: value for key, value in self._pending.items() if value.expires >= now
        }
        self._recent_commands = {
            entity_id: recent
            for entity_id, commands in self._recent_commands.items()
            if (
                recent := [
                    command for command in commands if command.report_deadline >= now
                ]
            )
        }
        if self.memory.ignore_sensor_until and self.memory.ignore_sensor_until <= now:
            self.memory.ignore_sensor_until = 0

    async def _light_report(self, now: float, old: State, new: State) -> None:
        changed = old.state != new.state
        before, brightness = helpers._brightness(old), helpers._brightness(new)
        if not changed and (new.state != STATE_ON or before == brightness):
            return
        self._clear_expired(now)
        entity_id = new.entity_id
        report = LightReport(
            new.state == STATE_ON,
            changed,
            before,
            brightness,
            new.context.id,
            new.context.parent_id,
            new.context.user_id,
        )
        if changed and not report.on:
            self.memory.dimmed_at.pop(entity_id, None)
            self._explicit.pop(entity_id, None)
        if (pending := self._pending.get(entity_id)) and pending.explains(report, now):
            self._note(
                "light_state",
                entity_id=entity_id,
                from_state=old.state,
                to_state=new.state,
                brightness_before=before,
                brightness_after=brightness,
                attributed="own_command",
                context_id=report.context_id,
                parent_id=report.parent_id,
            )
            self._apply_ignore_sensor_from_light_change(now, report.on, manual=False)
            return
        if any(
            command.explains_late(report, now)
            for command in reversed(self._recent_commands.get(entity_id, ()))
        ):
            self._note(
                "light_state",
                entity_id=entity_id,
                from_state=old.state,
                to_state=new.state,
                brightness_before=before,
                brightness_after=brightness,
                attributed="own_command_late",
                context_id=report.context_id,
                parent_id=report.parent_id,
            )
            self._apply_ignore_sensor_from_light_change(now, report.on, manual=False)
            return
        explicit = self._explicit.get(entity_id)
        explicit_change = explicit is not None and explicit[0] in (
            report.context_id,
            report.parent_id,
        )
        manual = (
            explicit_change or report.user_id is not None or report.parent_id is None
        )
        self._note(
            "light_state",
            entity_id=entity_id,
            from_state=old.state,
            to_state=new.state,
            brightness_before=before,
            brightness_after=brightness,
            attributed="manual" if manual else "external",
            explicit_brightness=explicit_change,
            user_id=report.user_id,
            context_id=report.context_id,
            parent_id=report.parent_id,
            last_changed=helpers._iso_stamp(new.last_changed.timestamp()),
        )
        if changed:
            if report.on and not explicit_change:
                self.memory.dimmed_at.pop(entity_id, None)
                self._explicit.pop(entity_id, None)
            changed_at = new.last_changed.timestamp()
            if (
                manual
                and self.settings.manual_hold
                and changed_at >= self._hold_cleared_at
            ):
                self.memory.hold_until = max(
                    self.memory.hold_until,
                    changed_at + self.settings.manual_hold,
                )
                self._note(
                    "manual_hold",
                    action="extend",
                    hold_until=helpers._iso_stamp(self.memory.hold_until),
                    entity_id=entity_id,
                )
            if self.settings.turn_off == TIMEOUT and report.on and manual:
                self.memory.timeout_started_at = now
            if manual and report.on and not explicit_change and helpers._dimmable(new):
                target = self.schedule.brightness(now)
                if target is not None and not self._same_brightness(
                    new, self._mapped_brightness(entity_id, target)
                ):
                    await self._command(
                        {entity_id},
                        target,
                        min(2, self.settings.transition),
                        new.context.id,
                        lit_only=True,
                        reason="reapply_schedule_after_manual_on",
                    )
        elif manual and new.last_updated.timestamp() >= self._brightness_resumed_at:
            self.memory.dimmed_at[entity_id] = new.last_updated.timestamp()
            self._pending.pop(entity_id, None)
            self._note(
                "manual_brightness_override",
                lights=[entity_id],
                context_id=report.context_id,
                user_id=report.user_id,
            )
        if report.on and brightness is not None and helpers._dimmable(new):
            observe_brightness_scale(self.hass, entity_id, brightness)
        if changed:
            self._apply_ignore_sensor_from_light_change(now, report.on, manual=manual)

    async def _sensor_report(
        self, now: float, entity_id: str, old: State | None, new: State
    ) -> None:
        s = self.settings
        changed = old is not None and old.state != new.state
        if changed:
            self._note(
                "sensor_state",
                entity_id=entity_id,
                from_state=None if old is None else old.state,
                to_state=new.state,
                role=(
                    "activation"
                    if entity_id == self.activation_sensor
                    else "clear"
                    if entity_id == self.clear_sensor
                    else "sensor"
                ),
                context_id=new.context.id,
                last_changed=helpers._iso_stamp(new.last_changed.timestamp()),
            )
        if (
            entity_id in self.sensor_ids
            and changed
            and s.turn_off == DOOR_CLOSED
            and entity_id == self.clear_sensor
        ):
            if old.state == STATE_ON and new.state == STATE_OFF:
                self.memory.door_closed_at = new.last_changed.timestamp()
                self._note(
                    "decision",
                    action="door_closed_timer_started",
                    door_closed_at=helpers._iso_stamp(self.memory.door_closed_at),
                )
            elif new.state != STATE_OFF:
                self.memory.door_closed_at = None
        await self._apply_sensor_turn_on(
            now,
            new.context.id,
            entity_id=entity_id,
            changed=changed,
            old_state=None if old is None else old.state,
            new_state=new.state,
            occurred=new.last_changed.timestamp(),
        )

    async def _apply_sensor_turn_on(
        self,
        now: float,
        parent_id: str | None,
        *,
        entity_id: str | None = None,
        changed: bool = False,
        old_state: str | None = None,
        new_state: str | None = None,
        occurred: float | None = None,
    ) -> None:
        """Turn lights on when an occupancy sensor flag rises."""
        from .room_sensors import occupancy_sensor_ids, sensor_entries

        s = self.settings
        entries = sensor_entries(self.config)
        occupancy = occupancy_sensor_ids(self.hass, entries)
        flag_state = self.room_flag_state(now)
        self.memory.visit_active = bool(flag_state["visit_active"])
        rising = []
        seeding = not self._counted_ready
        for candidate in occupancy:
            entry = next(item for item in entries if item["entity_id"] == candidate)
            state = self.hass.states.get(candidate)
            counted = (
                state is not None
                and state.state == entry["active_state"]
                and (
                    entry["on_seconds"] <= 0
                    or now >= state.last_changed.timestamp() + entry["on_seconds"]
                )
            )
            was = self._counted_active.get(candidate, False)
            self._counted_active[candidate] = counted
            if counted and not was and not seeding:
                rising.append(candidate)
        self._counted_ready = True
        if entity_id is not None and (
            not changed
            or entity_id not in occupancy
            or entity_id not in rising
        ):
            await self._reconcile(now, parent_id)
            return
        if entity_id is None:
            if not rising:
                await self._reconcile(now, parent_id)
                return
            entity_id = rising[0]
            state = self.hass.states.get(entity_id)
            if state is None:
                await self._reconcile(now, parent_id)
                return
            occurred = state.last_changed.timestamp()
            parent_id = state.context.id
        if await self._apply_scheduled_shutoff(now, parent_id):
            return
        occurred = now if occurred is None else occurred
        self._clear_expired(now)
        active_state = next(
            item["active_state"] for item in entries if item["entity_id"] == entity_id
        )
        if not (
            occurred >= self._hold_cleared_at
            and self.schedule.sensor_turn_on_allowed(occurred)
            and self.schedule.sensor_turn_on_allowed(now)
            and self.hass.states.is_state(entity_id, active_state)
        ):
            self._note(
                "decision",
                action="sensor_turn_on_skipped",
                reason="rule_or_hold_clear_window",
                sensor=entity_id,
            )
            return
        if self.memory.ignore_sensor_until > now:
            self._note(
                "decision",
                action="sensor_turn_on_skipped",
                reason="ignore_sensor_after_manual_off",
                ignore_sensor_until=helpers._iso_stamp(self.memory.ignore_sensor_until),
                sensor=entity_id,
            )
            return
        if occurred < self.memory.hold_until:
            self.memory.hold_until = max(
                self.memory.hold_until, occurred + s.manual_hold
            )
            self._note(
                "decision",
                action="sensor_turn_on_blocked_by_hold",
                hold_until=helpers._iso_stamp(self.memory.hold_until),
                sensor=entity_id,
            )
            return
        if s.turn_off == TIMEOUT:
            self.memory.timeout_started_at = now
        if not self._lit_fixtures():
            self._note(
                "decision",
                action="sensor_turn_on",
                sensor=entity_id,
                brightness=self.schedule.brightness(now),
            )
            await self._command(
                self._selected(now),
                self.schedule.brightness(now),
                0,
                parent_id,
                reason="sensor_turn_on",
            )

    def _clear_ignore_sensor_latch(self) -> None:
        """Allow the sensor to turn lights on again after a latch."""
        self._manual_off_pending = False
        if not self.memory.ignore_sensor_until:
            return
        self.memory.ignore_sensor_until = 0
        self._note("decision", action="ignore_sensor_cleared")

    def _latch_ignore_sensor_after_manual_off(self, now: float) -> None:
        """Ignore sensor turn-on until the next event after a full manual turn-off."""
        if self._lit_fixtures():
            return
        self._manual_off_pending = False
        if not self.schedule.ignore_sensor_after_manual_off(now):
            return
        next_at, _label = self.schedule.next_change(now)
        if next_at is None or next_at <= now:
            return
        self.memory.ignore_sensor_until = next_at
        self._note(
            "decision",
            action="ignore_sensor_after_manual_off",
            ignore_sensor_until=helpers._iso_stamp(next_at),
        )

    def _apply_ignore_sensor_from_light_change(
        self, now: float, on: bool, *, manual: bool
    ) -> None:
        """Latch after a full manual turn-off; clear the latch when lights come on."""
        if on:
            self._clear_ignore_sensor_latch()
            return
        if manual or self._manual_off_pending:
            self._latch_ignore_sensor_after_manual_off(now)
