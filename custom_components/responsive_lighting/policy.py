"""State and command attribution independent of Home Assistant I/O."""

from dataclasses import dataclass, field
from typing import Any

LATE_REPORT_GRACE = 60


@dataclass(slots=True)
class RoomMemory:
    """Room state retained across integration reloads and restarts."""

    hold_until: float = 0
    dimmed_at: dict[str, float] = field(default_factory=dict)
    last_scheduled_off: float = 0
    shutoff_plan: str | None = None
    door_closed_at: float | None = None
    timeout_started_at: float | None = None
    ignore_sensor_until: float = 0
    visit_active: bool = False

    @classmethod
    def restore(cls, data: dict[str, Any] | None, now: float) -> "RoomMemory":
        """Restore room state, allowing a first-time setup to start calmly."""
        if not data:
            return cls(last_scheduled_off=now)
        return cls(
            hold_until=data.get("hold_until", 0),
            dimmed_at=dict(data.get("dimmed_at", {})),
            last_scheduled_off=data.get("last_scheduled_off", now),
            shutoff_plan=data.get("shutoff_plan"),
            door_closed_at=data.get("door_closed_at"),
            timeout_started_at=data.get("timeout_started_at"),
            ignore_sensor_until=data.get("ignore_sensor_until", 0),
            visit_active=bool(data.get("visit_active", False)),
        )

    def serialize(self) -> dict[str, Any]:
        """Return a snapshot for Home Assistant storage."""
        return {
            "hold_until": self.hold_until,
            "dimmed_at": dict(self.dimmed_at),
            "last_scheduled_off": self.last_scheduled_off,
            "shutoff_plan": self.shutoff_plan,
            "door_closed_at": self.door_closed_at,
            "timeout_started_at": self.timeout_started_at,
            "ignore_sensor_until": self.ignore_sensor_until,
            "visit_active": self.visit_active,
        }


@dataclass(frozen=True, slots=True)
class LightReport:
    """A relevant power or brightness report."""

    on: bool
    power_changed: bool
    before: int | float | None
    brightness: int | float | None
    context_id: str
    parent_id: str | None
    user_id: str | None


@dataclass(frozen=True, slots=True)
class LightCommand:
    """A pending command which may explain a subsequent state report."""

    context_id: str
    expires: float
    on: bool
    percent: int | None = None
    fading: bool = False

    @property
    def report_deadline(self) -> float:
        """Allow asynchronous reports to arrive after the fade window."""
        return self.expires + LATE_REPORT_GRACE

    def _matches_context(self, report: LightReport) -> bool:
        return self.context_id in (report.context_id, report.parent_id)

    def _matches_brightness(self, report: LightReport) -> bool:
        return (
            self.percent is not None
            and report.brightness is not None
            and abs(report.brightness - self.percent * 255 / 100) <= 2.55
        )

    def explains_late(self, report: LightReport, now: float) -> bool:
        """Recognize a tagged reply or a later report of a commanded brightness."""
        if now > self.report_deadline or report.on != self.on:
            return False
        return self._matches_context(report) or (
            not report.power_changed
            and report.user_id is None
            and report.parent_id is None
            and self._matches_brightness(report)
        )

    def explains(self, report: LightReport, now: float) -> bool:
        """Recognize platform reports caused by a command or its fade."""
        if now > self.expires or report.on != self.on:
            return False
        same_context = self._matches_context(report)
        if not same_context and (report.user_id or report.parent_id):
            return False
        if not self.on or self.percent is None:
            return True
        target = self.percent * 255 / 100
        brightness = report.brightness
        if self._matches_brightness(report):
            return True
        if same_context:
            return report.power_changed or self.fading
        return (
            self.fading
            and report.before is not None
            and brightness is not None
            and (
                report.before < brightness <= target
                or report.before > brightness >= target
            )
        )
