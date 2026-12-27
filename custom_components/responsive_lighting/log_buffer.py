"""Bounded recent log records for the diagnostics download pack."""

from __future__ import annotations

import logging
import re
from collections import deque
from collections.abc import Iterable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

MAX_RECORDS = 100
DATA_LOG_BUFFER: HassKey[LogBuffer] = HassKey(f"{DOMAIN}_log_buffer")
_LOGGER_NAME = f"custom_components.{DOMAIN}"
# Command failures embed the room area; Matter sync failures embed a light id.
_AREA_COMMAND = re.compile(r"Could not update lighting for ([^:]+):")
_MATTER_SYNC = re.compile(r"Could not sync Matter On level for (\S+):")


class LogBuffer(logging.Handler):
    """Keep the newest integration log records for support dumps."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.setFormatter(logging.Formatter("%(message)s"))
        self._records: deque[dict[str, Any]] = deque(maxlen=MAX_RECORDS)

    def emit(self, record: logging.LogRecord) -> None:
        """Store one record; failures must not break the original log call."""
        try:
            entry: dict[str, Any] = {
                "time": dt_util.utc_from_timestamp(record.created).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": self.format(record),
            }
            if record.exc_info:
                entry["exception"] = logging.Formatter().formatException(record.exc_info)
            self._records.append(entry)
        except Exception:  # noqa: BLE001 - logging.Handler contract
            self.handleError(record)

    def records(self) -> list[dict[str, Any]]:
        """Return kept records, oldest first."""
        return list(self._records)


def async_setup_log_buffer(hass: HomeAssistant) -> LogBuffer:
    """Attach one buffer to the integration logger, replacing any prior handler."""
    buffer = LogBuffer()
    logger = logging.getLogger(_LOGGER_NAME)
    for old in [
        handler for handler in logger.handlers if isinstance(handler, LogBuffer)
    ]:
        logger.removeHandler(old)
    logger.addHandler(buffer)
    hass.data[DATA_LOG_BUFFER] = buffer
    return buffer


def recent_logs(
    hass: HomeAssistant,
    *,
    area: str | None = None,
    lights: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Return buffered warnings/errors, optionally scoped to one room.

    The integration logger is shared across rooms. Room diagnostics packs must
    not show another room's command failures (for example Workshop Tuya errors
    inside a Washroom download). Global Settings keeps the full buffer.
    """
    buffer = hass.data.get(DATA_LOG_BUFFER)
    records = buffer.records() if buffer is not None else []
    if area is None and lights is None:
        return records
    managed = frozenset(lights or ())
    scoped: list[dict[str, Any]] = []
    for row in records:
        message = str(row.get("message") or "")
        if match := _AREA_COMMAND.search(message):
            if match.group(1) == area:
                scoped.append(row)
            continue
        if match := _MATTER_SYNC.search(message):
            if match.group(1) in managed:
                scoped.append(row)
            continue
        scoped.append(row)
    return scoped
