"""Home Assistant repair issues for actionable Responsive Lighting failures."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

MISSING_CURVE_PRESET = "missing_curve_preset"
MATTER_ON_LEVEL_SYNC = "matter_on_level_sync"


def missing_curve_preset_issue_id(entry_id: str) -> str:
    """Return the repair issue id for a room missing a usable curve preset."""
    return f"{MISSING_CURVE_PRESET}_{entry_id}"


def matter_on_level_sync_issue_id(entity_id: str) -> str:
    """Return the repair issue id for a Matter On Level sync failure."""
    return f"{MATTER_ON_LEVEL_SYNC}_{entity_id}"


def async_create_missing_curve_preset_issue(
    hass: HomeAssistant, *, entry_id: str, room_name: str
) -> None:
    """Surface a room that cannot start because it has no curve preset."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        missing_curve_preset_issue_id(entry_id),
        config_entry_id=entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=MISSING_CURVE_PRESET,
        translation_placeholders={"room_name": room_name},
    )


def async_delete_missing_curve_preset_issue(
    hass: HomeAssistant, entry_id: str
) -> None:
    """Clear the missing-preset repair once the room loads successfully."""
    ir.async_delete_issue(hass, DOMAIN, missing_curve_preset_issue_id(entry_id))


def async_create_matter_on_level_sync_issue(
    hass: HomeAssistant, *, entity_id: str, error: str
) -> None:
    """Surface a failed Matter On Level write so plain turn-ons stay on schedule."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        matter_on_level_sync_issue_id(entity_id),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=MATTER_ON_LEVEL_SYNC,
        translation_placeholders={"entity_id": entity_id, "error": error},
    )


def async_delete_matter_on_level_sync_issue(
    hass: HomeAssistant, entity_id: str
) -> None:
    """Clear a Matter On Level sync repair after a successful write."""
    ir.async_delete_issue(hass, DOMAIN, matter_on_level_sync_issue_id(entity_id))
