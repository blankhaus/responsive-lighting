"""Scheduled and sensor-driven shutoff behavior for a room controller."""

from datetime import datetime
from math import isfinite

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import State
from homeassistant.util import dt as dt_util

from .const import (
    DOOR_CLOSED,
    SHUTOFF_CATCHUP_DONE,
    SHUTOFF_CATCHUP_MISSED,
    SHUTOFF_CATCHUP_PENDING,
    TIMEOUT,
    VACANCY,
)
from . import helpers


class ShutoffMixin:
    """Vacancy, door, timeout, and scheduled bedtime shutoff."""

    def _vacant_since(self, state: State, now: float) -> float:
        started = state.attributes.get("vacant_since")
        if isinstance(started, str):
            started = dt_util.parse_datetime(started)
        if isinstance(started, datetime):
            started = dt_util.as_utc(started).timestamp()
        if (
            isinstance(started, (int, float))
            and isfinite(started)
            and 0 < started <= now
        ):
            return started
        return state.last_changed.timestamp()

    def _off_deadline(self, now: float) -> float | None:
        s = self.settings
        if s.turn_off == VACANCY:
            state = (
                self.hass.states.get(self.clear_sensor) if self.clear_sensor else None
            )
            if (
                state is None
                or state.state != STATE_OFF
                or not self.sensor_clear_off_allowed(now)
            ):
                return None
            deadline = self._vacant_since(state, now) + self.schedule.vacancy_delay(now)
        elif s.turn_off == DOOR_CLOSED and self.memory.door_closed_at is not None:
            if not self.sensor_clear_off_allowed(now) or not self.hass.states.is_state(
                self.clear_sensor, STATE_OFF
            ):
                return None
            deadline = self.memory.door_closed_at + self.schedule.vacancy_delay(now)
        elif s.turn_off == TIMEOUT and self.memory.timeout_started_at is not None:
            deadline = self.memory.timeout_started_at + s.timeout
        else:
            return None
        return max(deadline, self.memory.hold_until)

    def sensor_clear_off_allowed(self, now: float) -> bool:
        """Return the effective rule for a sensor-driven shutoff."""
        return self.settings.turn_off in (
            VACANCY,
            DOOR_CLOSED,
        ) and not self.schedule.vacancy_paused(now)

    def unavailable_fixtures(self) -> set[str]:
        """Return managed lights that cannot confirm on or off yet."""
        return {
            entity_id
            for entity_id in self.lights
            if (state := self.hass.states.get(entity_id)) is None
            or state.state not in (STATE_ON, STATE_OFF)
        }

    def shutoff_catchup_status(self, now: float | None = None) -> str:
        """Return pending/missed/done for the latest due scheduled shutoff.

        ``done`` means the due shutoff is applied (or none is due). ``pending``
        means catch-up is waiting for unavailable fixtures. ``missed`` means a
        shutoff is outstanding while fixtures can report, including after a
        restart that must catch up overnight.
        """
        stamp = helpers._timestamp() if now is None else now
        due = self.schedule.scheduled_shutoff(stamp)
        if due is None or due <= self.memory.last_scheduled_off:
            return SHUTOFF_CATCHUP_DONE
        if self.unavailable_fixtures():
            return SHUTOFF_CATCHUP_PENDING
        return SHUTOFF_CATCHUP_MISSED

    async def _apply_scheduled_shutoff(self, now: float, parent_id: str | None) -> bool:
        """Apply a scheduled shutoff before accepting an automatic turn-on."""
        due = self.schedule.scheduled_shutoff(now)
        if due is None or due <= self.memory.last_scheduled_off:
            return False
        lit = self._lit_fixtures()
        pending = self.unavailable_fixtures()
        status = self.shutoff_catchup_status(now)
        # An empty command would otherwise "succeed" and mark the shutoff done while
        # unavailable fixtures may still come back on.
        if not lit and pending:
            self._note(
                "decision",
                action="scheduled_shutoff_waiting",
                due=helpers._iso_stamp(due),
                status=status,
                unavailable=pending,
            )
            return True
        if lit and not await self._command(
            lit, 0, 0, parent_id, reason="scheduled_shutoff"
        ):
            self._note(
                "decision",
                action="scheduled_shutoff_command_failed",
                due=helpers._iso_stamp(due),
                lights=lit,
            )
            return True
        if pending:
            self._note(
                "decision",
                action="scheduled_shutoff_waiting",
                due=helpers._iso_stamp(due),
                status=status,
                unavailable=pending,
            )
            return True
        self.memory.last_scheduled_off = due
        self.memory.hold_until = 0
        self.memory.dimmed_at.clear()
        self.memory.door_closed_at = None
        self.memory.timeout_started_at = None
        self._note(
            "decision",
            action="scheduled_shutoff_done",
            due=helpers._iso_stamp(due),
            status=SHUTOFF_CATCHUP_DONE,
        )
        return True
