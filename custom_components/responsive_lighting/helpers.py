"""Small shared helpers used by the room controller modules."""

from datetime import UTC, datetime
from math import isfinite

from homeassistant.core import State
from homeassistant.util import dt as dt_util


def _dimmable(state: State) -> bool:
    """Return whether a light state supports continuous brightness."""
    return bool(
        set(state.attributes.get("supported_color_modes") or ()) - {"onoff", "unknown"}
    )


def _brightness(state: State) -> int | float | None:
    """Return a finite brightness attribute, if present."""
    value = state.attributes.get("brightness")
    return value if isinstance(value, (int, float)) and isfinite(value) else None


def _timestamp() -> float:
    """Return the current UTC unix timestamp."""
    return dt_util.utcnow().timestamp()


def _iso_stamp(stamp: float | None) -> str | None:
    """Return an ISO-8601 UTC timestamp, or None."""
    if stamp is None:
        return None
    return datetime.fromtimestamp(stamp, UTC).isoformat()
