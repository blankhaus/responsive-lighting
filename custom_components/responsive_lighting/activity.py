"""Bounded per-room activity trail for diagnostics verification."""

from __future__ import annotations

from collections import deque
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

MAX_EVENTS = 200
STORE_VERSION = 1
_STORE_DELAY = 0.5


def activity_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the durable activity trail store for one room entry."""
    return Store(
        hass,
        STORE_VERSION,
        f"{DOMAIN}.{entry_id}.activity",
        atomic_writes=True,
    )


def _normalize_event(raw: Any) -> dict[str, Any] | None:
    """Accept a persisted event row or reject malformed data."""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    time = raw.get("time")
    if not isinstance(kind, str) or not kind:
        return None
    if not isinstance(time, str) or not time:
        return None
    event: dict[str, Any] = {"time": time, "kind": kind}
    for key, value in raw.items():
        if key in event or value is None:
            continue
        if isinstance(value, set):
            event[key] = sorted(value)
        else:
            event[key] = value
    return event


class ActivityTrail:
    """Newest activity events for one room, oldest first when exported.

    Events are kept in memory (capped) and mirrored to Home Assistant storage so
    diagnostics remain useful across reloads and restarts. There is no separate
    time-based retention: the event cap is the retention policy.
    """

    def __init__(self, maxlen: int = MAX_EVENTS) -> None:
        self._maxlen = maxlen
        self._events: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._store: Store[dict[str, Any]] | None = None
        self._persisted: list[dict[str, Any]] = []

    def bind_store(self, store: Store[dict[str, Any]]) -> None:
        """Attach the durable store used for delayed and flush saves."""
        self._store = store

    def restore(self, data: dict[str, Any] | None) -> None:
        """Replace in-memory events from a stored snapshot."""
        events: list[dict[str, Any]] = []
        raw_events = (data or {}).get("events")
        if isinstance(raw_events, list):
            for raw in raw_events:
                if event := _normalize_event(raw):
                    events.append(event)
        if self._maxlen > 0 and len(events) > self._maxlen:
            events = events[-self._maxlen :]
        self._events = deque(events, maxlen=self._maxlen)
        self._persisted = list(self._events)

    def serialize(self) -> dict[str, Any]:
        """Return a snapshot suitable for Home Assistant storage."""
        return {"events": list(self._events)}

    def note(self, kind: str, **details: Any) -> None:
        """Append one timestamped event; never raise into the room engine."""
        try:
            event = {
                "time": dt_util.utcnow().isoformat(),
                "kind": kind,
            }
            for key, value in details.items():
                if value is None:
                    continue
                if isinstance(value, set):
                    event[key] = sorted(value)
                else:
                    event[key] = value
            self._events.append(event)
            self._schedule_persist()
        except Exception:  # noqa: BLE001 - diagnostics must not break lighting
            return

    def records(self) -> list[dict[str, Any]]:
        """Return kept events, oldest first."""
        return list(self._events)

    def _schedule_persist(self) -> None:
        """Debounce writes so high-frequency sensor traffic does not thrash disk."""
        if self._store is None:
            return
        snapshot = self.serialize()["events"]
        if snapshot == self._persisted:
            return
        self._persisted = snapshot
        self._store.async_delay_save(self.serialize, _STORE_DELAY)

    async def async_load(self) -> None:
        """Load previously saved events from disk."""
        if self._store is None:
            return
        self.restore(await self._store.async_load())

    async def async_save(self) -> None:
        """Flush the current trail immediately (close / tests)."""
        if self._store is None:
            return
        data = self.serialize()
        self._persisted = list(data["events"])
        await self._store.async_save(data)

    async def async_remove(self) -> None:
        """Delete the durable trail when the room entry is removed."""
        if self._store is None:
            return
        await self._store.async_remove()
        self._events.clear()
        self._persisted = []
