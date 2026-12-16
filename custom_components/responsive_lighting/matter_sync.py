"""Matter On Level sync for a room controller."""

from . import helpers
from .on_level import async_sync_on_levels


class MatterSyncMixin:
    """Keep Matter On Level presets aligned with the schedule."""

    async def _sync_on_levels(self) -> None:
        while (target := self.schedule.brightness(helpers._timestamp())) is not None:
            lights = self.lights
            for entity_id in lights:
                state = self.hass.states.get(entity_id)
                if state is None or not helpers._dimmable(state):
                    continue
                await async_sync_on_levels(
                    self.hass, [entity_id], self._mapped_brightness(entity_id, target)
                )
            if lights == self.lights and target == self.schedule.brightness(
                helpers._timestamp()
            ):
                return
