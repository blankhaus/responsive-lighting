"""Brightness, colour, and power reconciliation for a room controller."""

from homeassistant.const import STATE_OFF
from homeassistant.core import State

from . import helpers
from .color import color_service_data, same_color_service


class ReconcileMixin:
    """Apply shutoff deadlines and keep lit fixtures on the schedule."""

    async def _reconcile(self, now: float, parent_id: str | None = None) -> None:
        self._clear_expired(now)
        if self._on_level_task is None or self._on_level_task.done():
            self._on_level_task = self.hass.async_create_task(self._sync_on_levels())
        if await self._apply_scheduled_shutoff(now, parent_id):
            return
        lit = self._lit_fixtures()
        deadline = self._off_deadline(now)
        # An empty command still "succeeds" and would spam the activity trail every
        # minute while the vacancy/door deadline stays in the past with nothing lit.
        if (
            lit
            and deadline is not None
            and deadline <= now
            and await self._command(
                lit, 0, 0, parent_id, reason="vacancy_or_timeout_shutoff"
            )
        ):
            self._note(
                "decision",
                action="vacancy_or_timeout_shutoff",
                off_deadline=helpers._iso_stamp(deadline),
                lights=lit,
            )
            self.memory.hold_until = 0
            self.memory.dimmed_at.clear()
            self._room_light_brightness = None
            self.memory.door_closed_at = None
            self.memory.timeout_started_at = None
            lit.clear()
        await self._reconcile_brightness(now, lit, parent_id)

    async def _reconcile_brightness(
        self, now: float, lit: set[str], parent_id: str | None
    ) -> None:
        target = self.schedule.brightness(now)
        selection = self.schedule.selected_lights(now)
        selected = self._selected(now)
        previous = self._selection
        self._selection = selection
        # When a schedule event changes the light selection (for example from an
        # override back to the room defaults), turn on newly selected fixtures if
        # the room is already lit. Do not expand the set on ordinary brightness ticks.
        if (
            lit
            and target is not None
            and previous is not None
            and selection != previous
        ):
            missing = {
                entity_id
                for entity_id in selected - lit
                if (state := self.hass.states.get(entity_id)) is not None
                and state.state == STATE_OFF
            }
            if missing:
                await self._command(
                    missing,
                    target,
                    self.settings.transition,
                    parent_id,
                    reason="selection_expand",
                )
                lit |= missing
        adjust = {
            entity_id
            for entity_id in selected & lit
            if target is not None
            and entity_id not in self.memory.dimmed_at
            and (state := self.hass.states.get(entity_id)) is not None
            and helpers._dimmable(state)
            and not self._same_brightness(
                state, self._mapped_brightness(entity_id, target)
            )
            and not (
                (pending := self._pending.get(entity_id))
                and pending.fading
                and pending.percent == self._mapped_brightness(entity_id, target)
                and pending.expires >= now
            )
        }
        if adjust:
            await self._command(
                adjust,
                target,
                self.settings.transition,
                parent_id,
                lit_only=True,
                reason="brightness_reconcile",
            )
        # Colour is sticky until the next turn_on. After an options save/reload (or a
        # mid-event colour edit), re-push colour for schedule-controlled fixtures even
        # when brightness already matches. Skip manual holds and brightness overrides.
        if target is None or self.memory.hold_until > now:
            return
        colour_adjust = {
            entity_id
            for entity_id in selected & lit
            if entity_id not in adjust
            and entity_id not in self.memory.dimmed_at
            and (state := self.hass.states.get(entity_id)) is not None
            and (
                desired := color_service_data(
                    state, self._color_for(entity_id, now)
                )
            )
            and not same_color_service(state, desired)
            and not (
                (pending := self._pending.get(entity_id))
                and pending.fading
                and pending.expires >= now
            )
        }
        if colour_adjust:
            await self._command(
                colour_adjust,
                target,
                self.settings.transition,
                parent_id,
                lit_only=True,
                reason="colour_reconcile",
            )

    @staticmethod
    def _same_brightness(state: State, target: int) -> bool:
        actual = helpers._brightness(state)
        return actual is not None and round(actual * 100 / 255) == target
