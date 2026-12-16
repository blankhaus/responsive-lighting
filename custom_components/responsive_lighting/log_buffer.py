"""Bounded recent log records for the diagnostics download pack."""

from __future__ import annotations

import logging
from collections import deque
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

MAX_RECORDS = 100
DATA_LOG_BUFFER: HassKey[LogBuffer] = HassKey(f"{DOMAIN}_log_buffer")
_LOGGER_NAME = f"custom_components.{DOMAIN}"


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
                entry["exception"] = self.formatException(record.exc_info)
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


def recent_logs(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return buffered warnings/errors, or an empty list before setup."""
    buffer = hass.data.get(DATA_LOG_BUFFER)
    return buffer.records() if buffer is not None else []
