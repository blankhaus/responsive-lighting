"""Integration constants."""

from homeassistant.util.hass_dict import HassKey

DOMAIN = "responsive_lighting"
ROOM_EDITOR_URL: HassKey[str] = HassKey("responsive_lighting_room_editor_url")
PLATFORMS = ["light", "sensor", "binary_sensor", "switch"]
NAME = "Responsive Lighting"
CONFIG_MINOR_VERSION = 8
ALLOW = "allow"
BLOCK = "block"
MANUAL = "manual"
OCCUPANCY = "occupancy"
DOOR = "door"
VACANCY = "vacancy"
DOOR_CLOSED = "door_closed"
TIMEOUT = "timeout"
# Home Assistant binary_sensor device classes that mean open/closed contact.
DOOR_SENSOR_CLASSES = frozenset({"door", "garage_door", "window", "opening"})

SHUTOFF_CATCHUP_PENDING = "pending"
SHUTOFF_CATCHUP_MISSED = "missed"
SHUTOFF_CATCHUP_DONE = "done"
SHUTOFF_CATCHUP_STATES = (
    SHUTOFF_CATCHUP_PENDING,
    SHUTOFF_CATCHUP_MISSED,
    SHUTOFF_CATCHUP_DONE,
)

DEFAULTS = {
    "turn_on": OCCUPANCY,
    "turn_off": VACANCY,
    "day_vacancy_minutes": 30,
    "door_close_seconds": 15,
    "timeout_minutes": 15,
    "manual_hold_minutes": 30,
    "night_pct": 1,
    "noon_pct": 65,
    "min_brightness": 1,
    "max_brightness": 100,
    "transition_seconds": 20,
}
