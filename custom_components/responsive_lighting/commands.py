"""Issue batched light.turn_on / turn_off commands for a room controller."""

import logging
from collections import defaultdict
from typing import Any

from homeassistant.components.light import LightEntityFeature
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from . import helpers
from .brightness import absolute_for_light
from .color import color_service_data, normalize_light_colors
from .policy import LightCommand

_LOGGER = logging.getLogger(__name__)


class CommandMixin:
    """Map schedule targets to Home Assistant light service calls."""

    def _mapped_brightness(self, entity_id: str, percent: float) -> int:
        """Map a schedule percent into the absolute level for one light."""
        return absolute_for_light(self.config, entity_id, percent)

    def _selected(self, now: float) -> set[str]:
        return self.timeline_lights.get(
            self.schedule.selected_lights(now), self.default_lights
        )

    def _lit_fixtures(self) -> set[str]:
        return {
            entity
            for entity in self.lights
            if self.hass.states.is_state(entity, STATE_ON)
        }

    def _room_light_colors(self) -> dict[str, dict[str, Any]]:
        try:
            return normalize_light_colors(self.config.get("light_colors"))
        except ValueError:
            return {}

    def _color_for(self, entity_id: str, now: float | None = None) -> dict[str, Any]:
        stamp = helpers._timestamp() if now is None else now
        color = self.schedule.color_for_light(
            stamp, entity_id, self._room_light_colors()
        )
        return dict(color) if color else {}

    async def _command(
        self,
        ids: set[str],
        percent: int | None,
        transition: float,
        parent_id: str | None,
        *,
        lit_only: bool = False,
        reason: str | None = None,
    ) -> bool:
        now = helpers._timestamp()
        batches: dict[
            tuple[int | None, float | None, tuple[tuple[str, Any], ...]], list[str]
        ] = defaultdict(list)
        for entity_id in sorted(ids):
            state = self.hass.states.get(entity_id)
            if not state or state.state not in (STATE_ON, STATE_OFF):
                continue
            if (percent == 0 or lit_only) and state.state != STATE_ON:
                continue
            dimmable = helpers._dimmable(state)
            mapped = (
                None
                if percent is None or percent == 0 or not dimmable
                else self._mapped_brightness(entity_id, percent)
            )
            duration = None
            if (
                percent is not None
                and dimmable
                and (
                    (state.attributes.get("supported_features") or 0)
                    & LightEntityFeature.TRANSITION
                )
            ):
                duration = (
                    transition if percent and mapped and state.state == STATE_ON else 0
                )
            color_data: dict[str, Any] = {}
            # Brightness ticks during a schedule fade should not re-push colour.
            # Colour is applied once via colour_reconcile (or on turn-on paths).
            if percent != 0 and reason != "brightness_reconcile":
                color_data = color_service_data(state, self._color_for(entity_id, now))
            color_key = tuple(
                (
                    key,
                    tuple(value) if isinstance(value, list) else value,
                )
                for key, value in sorted(color_data.items())
            )
            batches[(mapped, duration, color_key)].append(entity_id)
        succeeded = True
        for (level, duration, color_key), entities in batches.items():
            context = Context(parent_id=parent_id)
            data: dict[str, Any] = {ATTR_ENTITY_ID: entities}
            if level is not None:
                data["brightness_pct"] = level
            if duration is not None:
                data["transition"] = duration
            color_data = {
                key: list(value) if isinstance(value, tuple) else value
                for key, value in color_key
            }
            data.update(color_data)
            service = "turn_off" if percent == 0 else "turn_on"
            command = LightCommand(
                context.id,
                helpers._timestamp() + (duration + 10 if duration else 30),
                percent != 0,
                level,
                bool(duration),
            )
            for entity_id in entities:
                self._pending[entity_id] = command
            try:
                await self.hass.services.async_call(
                    "light",
                    service,
                    data,
                    blocking=True,
                    context=context,
                )
            except HomeAssistantError as err:
                _LOGGER.warning(
                    "Could not update lighting for %s: %s", self.config["area"], err
                )
                succeeded = False
                for entity_id in entities:
                    self._pending.pop(entity_id, None)
                self._note(
                    "light_command",
                    service=service,
                    lights=entities,
                    brightness_pct=level,
                    transition=duration,
                    curve_percent=percent,
                    color=color_data or None,
                    parent_id=parent_id,
                    context_id=context.id,
                    reason=reason,
                    ok=False,
                    error=str(err),
                )
            else:
                for entity_id in entities:
                    self._recent_commands.setdefault(entity_id, []).append(command)
                self._note(
                    "light_command",
                    service=service,
                    lights=entities,
                    brightness_pct=level,
                    transition=duration,
                    curve_percent=percent,
                    color=color_data or None,
                    parent_id=parent_id,
                    context_id=context.id,
                    reason=reason,
                    ok=True,
                )
        return succeeded
