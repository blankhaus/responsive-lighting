"""Ordered changes at clock and solar times."""

import itertools
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, tzinfo
from functools import lru_cache
from math import isfinite
from typing import Any

from .color import chart_color_from_change, color_from_event, normalize_light_colors
from .const import ALLOW, BLOCK, DOOR_CLOSED, MANUAL, VACANCY
from .curves import apply_curve_ratio, curve_progress, morning_progress
from .schedule import DAY, Settings, SolarTimes, _progress

SOLAR_LABELS = {
    "nautical_dawn": "Nautical Dawn",
    "dawn": "Civil Dawn",
    "golden_hour_sunrise": "Sunrise Golden Hour",
    "sunrise": "Sunrise",
    "noon": "Solar Noon",
    "golden_hour_sunset": "Sunset Golden Hour",
    "sunset": "Sunset",
    "dusk": "Civil Dusk",
    "nautical_dusk": "Nautical Dusk",
}


@dataclass(frozen=True, slots=True)
class Change:
    """An edit to any number of settings at one point in the day."""

    anchor: str
    at: time | None
    name: str
    brightness: int | None
    brightness_level: str | None
    curve_shape: str
    fade: bool
    ratio: float
    lights: tuple[str, ...] | None
    sensor_on: str | None
    vacancy_off: str | None
    vacancy_delay: float | None
    shutoff: bool
    color: Mapping[str, Any] | None
    light_colors: Mapping[str, Mapping[str, Any]] | None

    @classmethod
    def from_config(
        cls, values: Mapping[str, Any], default_delay: float | None = None
    ) -> "Change":
        anchor = values["anchor"]
        clock_based = anchor in ("clock", "sunset_or_time")
        if not clock_based and anchor not in SOLAR_LABELS:
            raise ValueError("Unknown time anchor")
        at = time.fromisoformat(values["time"]) if clock_based else None
        if at is not None and at.tzinfo is not None:
            raise ValueError("Clock time must be local")
        brightness = values.get("brightness")
        level = values.get("brightness_level")
        configured_ratio = values.get("curve_ratio")
        ratio = 1 if configured_ratio is None else float(configured_ratio)
        if ratio <= 0 or not isfinite(ratio):
            raise ValueError("Curve ratio must be a positive finite multiplier")
        delay = values.get("vacancy_minutes")
        shape = values.get("curve_shape") or "linear"
        shape = {"standard": "linear", "solar": "s_curve"}.get(shape, shape)
        if shape not in ("linear", "tanh", "reverse_tanh", "s_curve"):
            raise ValueError("Unknown curve shape")
        lights = values.get("lights")
        lights_mode = values.get("lights_mode")
        if lights_mode == "override" and not lights:
            raise ValueError("Choose lights for the timed override")
        light_selection = None
        if lights_mode == "default":
            light_selection = ()
        elif lights_mode == "override":
            light_selection = tuple(lights)
        color = color_from_event(values)
        light_colors = None
        if "light_colors" in values:
            light_colors = normalize_light_colors(values.get("light_colors"))
        return cls(
            anchor,
            at,
            (values.get("name") or "").strip(),
            int(brightness) if brightness is not None else None,
            level if level in ("minimum", "maximum", "solar") else None,
            shape,
            values.get("brightness_change") == "fade",
            ratio,
            light_selection,
            values.get("sensor_on")
            if values.get("sensor_on") in (ALLOW, BLOCK)
            else None,
            values.get("vacancy_off")
            if values.get("vacancy_off") in (ALLOW, BLOCK)
            else None,
            float(delay) * 60
            if delay is not None
            else (default_delay if "vacancy_minutes" in values else None),
            bool(values.get("shutoff")),
            color,
            light_colors or None,
        )

    @property
    def label(self) -> str:
        """Name the change in the editor and diagnostics."""
        return (self.name if self.anchor == "clock" else "") or self.when_label

    @property
    def when_label(self) -> str:
        """Describe the event's clock or solar anchor."""
        if self.at is None:
            return SOLAR_LABELS[self.anchor]
        clock = self.at.strftime("%H:%M:%S" if self.at.second else "%H:%M")
        return (
            f"Later of sunset and {clock}" if self.anchor == "sunset_or_time" else clock
        )


class TimelineSchedule:
    """Evaluate the room's editable timetable."""

    def __init__(
        self,
        settings: Settings,
        zone: tzinfo,
        solar: Callable[[date], SolarTimes],
        config: Mapping[str, Any],
    ) -> None:
        self.settings = settings
        self.zone = zone
        self.solar = solar
        self.default_lights = tuple(config.get("lights", ()))
        self.default_vacancy_delay = (
            settings.door_delay
            if settings.turn_off == DOOR_CLOSED
            else settings.day_vacancy
        )
        self.changes = tuple(
            Change.from_config(item, self.default_vacancy_delay)
            for item in config["triggers"]
        )
        self._dawn_for_day = lru_cache(maxsize=5)(self._dawn_start)
        self._events_for_day = lru_cache(maxsize=5)(self._build_events)
        self._brightness_for_day = lru_cache(maxsize=5)(self._build_brightness_points)

    def local(self, stamp: float) -> datetime:
        """Return the local date and time of a timestamp."""
        return datetime.fromtimestamp(stamp, self.zone)

    def clock(self, day: date, at: time) -> float:
        """Resolve a local wall time to an instant."""
        return datetime.combine(day, at, self.zone).timestamp()

    def _build_events(self, day: date) -> tuple[tuple[float, Change], ...]:
        solar = self.solar(day)
        start, end = self.clock(day, time.min), self.clock(day + DAY, time.min)
        events = []
        for change in self.changes:
            if change.anchor in solar.missing:
                continue
            stamp = (
                self.clock(day, change.at)
                if change.at is not None
                else getattr(solar, change.anchor)
            )
            if change.anchor == "sunset_or_time" and "sunset" not in solar.missing:
                stamp = max(stamp, solar.sunset)
            if stamp is not None and start <= stamp < end:
                events.append((stamp, change))
        return tuple(sorted(events, key=lambda pair: pair[0]))

    def _applied(self, stamp: float):
        day = self.local(stamp).date()
        for at, change in self._events_for_day(day):
            if at > stamp:
                break
            yield at, change

    def _dawn_start(self, day: date) -> float:
        solar = self.solar(day)
        return next(
            (
                at
                for at, change in self._events_for_day(day)
                if change.anchor in ("dawn", "nautical_dawn") and at <= solar.sunrise
            ),
            min(solar.dawn, solar.sunrise),
        )

    def _solar_progress(self, day: date, stamp: float) -> float:
        return morning_progress(
            _progress(stamp, self._dawn_for_day(day), self.solar(day).noon)
        )

    def _build_brightness_points(
        self, day: date
    ) -> tuple[tuple[float, int, Change | None], ...]:
        solar = self.solar(day)
        events = self._events_for_day(day)
        low, high = sorted((self.settings.night_pct, self.settings.noon_pct))
        points = []
        solar_morning = False
        for at, change in events:
            if change.brightness is not None:
                level = change.brightness
            elif change.brightness_level == "minimum":
                level = low
            elif change.brightness_level == "maximum":
                level = high
            elif change.brightness_level == "solar":
                solar_morning |= at < solar.noon
                progress = self._solar_progress(day, at)
                level = round(low + (high - low) * progress)
            else:
                continue
            points.append((at, level, change))
        if solar_morning and not any(at == solar.noon for at, _, _ in points):
            points.append((solar.noon, high, None))
        return tuple(sorted(points, key=lambda point: point[0]))

    def _fade_level(
        self,
        stamp: float,
        day: date,
        start: float,
        level: int,
        at: float,
        target: int,
        change: Change | None,
    ) -> int:
        follow_solar = change is None or (
            change.brightness is None and change.brightness_level == "solar"
        )
        if follow_solar:
            # A solar fade begins at the scheduled dawn (civil dawn by default).
            start = max(start, self._dawn_for_day(day))
            if stamp <= start:
                return level
            low = self._solar_progress(day, start)
            high = self._solar_progress(day, at)
            fraction = (
                (self._solar_progress(day, stamp) - low) / (high - low)
                if high > low
                else _progress(stamp, start, at)
            )
        else:
            fraction = curve_progress(
                _progress(stamp, start, at), change.curve_shape if change else "linear"
            )
        progress = apply_curve_ratio(fraction, change.ratio if change else 1)
        return round(level + (target - level) * progress)

    def brightness(self, stamp: float) -> int | None:
        day = self.local(stamp).date()
        points = self._brightness_for_day(day)
        previous = self._brightness_for_day(day - DAY)
        start, level = (
            previous[-1][:2] if previous else (self.clock(day, time.min), None)
        )
        for at, target, change in points:
            if at > stamp:
                if level is not None and (change is None or change.fade):
                    return self._fade_level(
                        stamp, day, start, level, at, target, change
                    )
                # A later same-day set (or other non-fade) holds the current level.
                # Do not look ahead to tomorrow's overnight fade while this point is pending.
                return level
            start, level = at, target
        # Continue a fade whose endpoint falls after midnight on the next local day.
        # Only reaches here after today's brightness points are exhausted.
        if level is not None:
            upcoming = self._brightness_for_day(day + DAY)
            if upcoming:
                at, target, change = upcoming[0]
                if change is not None and change.fade and at > stamp:
                    return self._fade_level(
                        stamp, day, start, level, at, target, change
                    )
        return level

    def selected_lights(self, stamp: float) -> tuple[str, ...]:
        return self._latest(stamp, "lights", ())

    def color_for_light(
        self,
        stamp: float,
        entity_id: str,
        room_light_colors: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> Mapping[str, Any] | None:
        """Resolve colour for one fixture: event per-light, then room per-light.

        Legacy event-wide colour is still honored when present in older configs.
        """
        room_colors = room_light_colors or {}
        for _, change in reversed(tuple(self._applied(stamp))):
            if change.light_colors and entity_id in change.light_colors:
                return change.light_colors[entity_id]
            if change.color is not None:
                return room_colors.get(entity_id) or change.color
        previous_day = self.local(stamp).date() - DAY
        for _, change in reversed(self._events_for_day(previous_day)):
            if change.light_colors and entity_id in change.light_colors:
                return change.light_colors[entity_id]
            if change.color is not None:
                return room_colors.get(entity_id) or change.color
        return room_colors.get(entity_id)

    def sensor_turn_on_allowed(self, stamp: float) -> bool:
        return (
            self.settings.turn_on != MANUAL
            and self._latest(stamp, "sensor_on", BLOCK) == ALLOW
        )

    def vacancy_paused(self, stamp: float) -> bool:
        return self._latest(stamp, "vacancy_off", BLOCK) == BLOCK

    def vacancy_delay(self, stamp: float) -> float:
        return self._latest(stamp, "vacancy_delay", self.default_vacancy_delay)

    def _latest(self, stamp: float, key: str, default):
        for _, change in reversed(tuple(self._applied(stamp))):
            if (value := getattr(change, key)) is not None:
                return value
        previous_day = self.local(stamp).date() - DAY
        for _, change in reversed(self._events_for_day(previous_day)):
            if (value := getattr(change, key)) is not None:
                return value
        return default

    def scheduled_shutoff(self, stamp: float) -> float | None:
        """Return the most recent shutoff at or before stamp, including yesterday.

        Looking only at the current local day missed overnight catch-up: a 23:00
        bedtime is invisible to a 00:05 restart on the next calendar day.
        """
        day = self.local(stamp).date()
        return max(
            (
                at
                for date_ in (day - DAY, day)
                for at, change in self._events_for_day(date_)
                if change.shutoff and at <= stamp
            ),
            default=None,
        )

    def shutoff_plan(self) -> str:
        return json.dumps(
            [
                [change.anchor, change.at.isoformat() if change.at else None]
                for change in self.changes
                if change.shutoff
            ]
        )

    def dimming_boundary(self, stamp: float) -> float:
        day = self.local(stamp).date()
        return max(
            (
                at
                for date_ in (day - DAY, day)
                for at, _, _ in self._brightness_for_day(date_)
                if at <= stamp
            ),
            default=0,
        )

    def brightness_anchor_starts_fade(self, boundary: float) -> bool:
        """Return whether a brightness anchor begins a fade segment."""
        day = self.local(boundary).date()
        for date_ in (day - DAY, day):
            for at, _, change in self._brightness_for_day(date_):
                if at == boundary:
                    return bool(change and change.fade)
        return False

    def day_edges(self, day: date) -> list[float]:
        start = self.clock(day, time.min)
        end = self.clock(day + DAY, time.min)
        dawn = self._dawn_for_day(day)
        return sorted(
            {
                start,
                *([dawn] if start < dawn < end else []),
                *(at for at, _ in self._events_for_day(day)),
                *(at for at, _, _ in self._brightness_for_day(day)),
            }
        )

    def next_change(self, stamp: float) -> tuple[float | None, str | None]:
        day = self.local(stamp).date()
        for date_ in (day, day + DAY):
            for at, change in self._events_for_day(date_):
                if at > stamp:
                    return at, change.label
        return None, None

    def active_change(self, stamp: float) -> str | None:
        applied = tuple(self._applied(stamp))
        if not applied:
            applied = self._events_for_day(self.local(stamp).date() - DAY)
        return applied[-1][1].label if applied else None

    def preview(
        self,
        day: date,
        light_names: Callable[[tuple[str, ...]], list[str]] | None = None,
    ) -> dict[str, Any]:
        start = self.clock(day, time.min)
        end = self.clock(day + DAY, time.min)
        changes = self._events_for_day(day)
        edges = [*self.day_edges(day), end]
        solar = self.solar(day)

        def offset(stamp: float) -> float:
            return round((stamp - start) / 60, 4)

        def intervals(predicate):
            ranges = []
            for left, right in itertools.pairwise(edges):
                if not predicate(left):
                    continue
                if ranges and ranges[-1][1] == offset(left):
                    ranges[-1][1] = offset(right)
                else:
                    ranges.append([offset(left), offset(right)])
            return ranges

        points = {*range(int(start), int(end), 300), *edges}
        points.update(
            max(start, at - 1)
            for at, change in changes
            if at > start and not change.fade
        )
        # Sample overnight-spanning fades more densely so tanh / s-curve charts
        # stay smooth across local midnight instead of jumping between 5-minute steps.
        brightness_points = self._brightness_for_day(day)
        previous_points = self._brightness_for_day(day - DAY)
        upcoming_points = self._brightness_for_day(day + DAY)
        if (
            brightness_points
            and upcoming_points
            and upcoming_points[0][2] is not None
            and upcoming_points[0][2].fade
            and brightness_points[-1][0] < end <= upcoming_points[0][0]
        ):
            points.update(range(int(brightness_points[-1][0]), int(end), 60))
        if (
            previous_points
            and brightness_points
            and brightness_points[0][2] is not None
            and brightness_points[0][2].fade
            and previous_points[-1][0] < start < brightness_points[0][0]
        ):
            points.update(
                range(int(start), int(min(brightness_points[0][0], end)), 60)
            )
        stamps = sorted(points)
        events = [
            (name, stamp)
            for anchor, name in SOLAR_LABELS.items()
            if anchor not in solar.missing
            and (stamp := getattr(solar, anchor)) is not None
        ]
        events.extend((change.label, at) for at, change in changes)
        row_indexes = {id(change): index for index, change in enumerate(self.changes)}
        activation = self.settings.turn_on != MANUAL
        clearing = self.settings.turn_off in (VACANCY, DOOR_CLOSED)
        # Chart overlays always follow preset event rules so Global Settings
        # shows turn-on/shutoff windows even before a room attaches sensors.
        turn_on_rule = lambda at: self._latest(at, "sensor_on", BLOCK) == ALLOW
        shutoff_rule = lambda at: self._latest(at, "vacancy_off", BLOCK) == ALLOW

        def lights_for(selection: tuple[str, ...]) -> list[str] | None:
            lights = selection or self.default_lights
            if not lights:
                return None
            return light_names(lights) if light_names else list(lights)

        event_points = [
            {
                "index": row_indexes[id(change)],
                "label": change.label,
                "minute": offset(at),
                "time": self.local(at).strftime(
                    "%H:%M:%S" if self.local(at).second else "%H:%M"
                ),
                "brightness": self.brightness(at),
                "light_selection": selection,
                "lights": lights_for(selection),
                "inactivity_minutes": self.vacancy_delay(at) / 60,
                # Chart/tooltips always follow event rules so Global Settings can
                # preview windows before a room attaches a sensor.
                "sensor_on": turn_on_rule(at),
                "sensor_off": shutoff_rule(at),
                "sensor_on_rule": turn_on_rule(at),
                "sensor_off_rule": shutoff_rule(at),
                "sensor_on_active": (
                    self.sensor_turn_on_allowed(at) if activation else None
                ),
                "sensor_off_active": (
                    not self.vacancy_paused(at) if clearing else None
                ),
                "shutoff": change.shutoff,
                "color": chart_color_from_change(change.color, change.light_colors),
                "light_colors": (
                    {key: dict(value) for key, value in change.light_colors.items()}
                    if change.light_colors
                    else None
                ),
            }
            for at, change in changes
            for selection in (self.selected_lights(at),)
        ]
        def solar_clock(stamp: float | None) -> str | None:
            if stamp is None:
                return None
            local = self.local(stamp)
            return local.strftime("%H:%M:%S" if local.second else "%H:%M")

        return {
            "date": day.isoformat(),
            "estimated_solar_times": solar.estimated,
            "solar_times": {
                "dawn": solar_clock(solar.dawn),
                "sunrise": solar_clock(solar.sunrise),
                "noon": solar_clock(solar.noon),
                "sunset": solar_clock(solar.sunset),
                "missing": sorted(solar.missing),
            },
            "minutes": [offset(at) for at in stamps],
            "brightness": [self.brightness(min(at, end - 1)) for at in stamps],
            "clock_labels": [
                self.local(at).strftime("%H:%M") if at < end else "24:00"
                for at in stamps
            ],
            "ticks": [offset(self.clock(day, time(hour))) for hour in range(0, 24, 6)]
            + [offset(end)],
            "tick_labels": ["00:00", "06:00", "12:00", "18:00", "24:00"],
            # Exclusive chart bands: no fill when neither rule is on.
            "sensor_on_only": intervals(
                lambda at: turn_on_rule(at) and not shutoff_rule(at)
            ),
            "sensor_off_only": intervals(
                lambda at: shutoff_rule(at) and not turn_on_rule(at)
            ),
            "sensor_both": intervals(
                lambda at: turn_on_rule(at) and shutoff_rule(at)
            ),
            "event_points": event_points,
            "default_inactivity_minutes": self.default_vacancy_delay / 60,
            "shutoff_minutes": sorted(
                {offset(at) for at, change in changes if change.shutoff}
            ),
            "events": [
                (label, self.local(at).isoformat(), self.brightness(at))
                for label, at in sorted(
                    dict.fromkeys(events), key=lambda point: point[1]
                )
                if start <= at < end
            ],
        }
