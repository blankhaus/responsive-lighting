# Changelog

## 1.0.6

- A room can use more than one trigger. Each trigger chooses which state counts, how long that state must hold, and how long it stays active after it clears. The room stays occupied while any trigger is still active. The room delay starts only after every trigger is inactive. A door set to Closed holds the room only during a visit that another trigger started, so sitting still with the door closed no longer turns the lights off.

## 1.0.5

- Per-event **Ignore sensor after a manual turn-off**: after you turn the lights off, the sensor will not turn them on again until the next event. Inactivity timeout and scheduled shutoff do not start this. Turning the lights on again, or the next event, ends it.

## 1.0.4

- Vacancy / door shutoff no longer logs an empty decision every minute once lights are already off.
- Collapsed Matter On Level calibrations (for example a 4-step span) are rejected and dropped so mapping falls back to the full 1–254 range.
- Room diagnostics only include that room’s warnings (another room’s Tuya / command failures no longer appear in the pack).
- Finishing an event edit (Done) keeps that event in view instead of leaving the dialog scrolled past it.
- Room entities cleaned up: one **Manual** switch (hold + brightness override), **Active Event** / **Next Event** sensors, diagnostic lights named after each configured light, and removed Brightness / policy binary / mapped-brightness sensors.
- Manual brightness overrides stick while the room would stay lit; the schedule no longer steals the level at the next event. Overrides clear on vacancy/timeout shutoff, Manual clear, or when the light is turned off.

## 1.0.3

- Door / window / opening contacts chosen as the room **Sensor** use door-close timing (they were incorrectly treated as occupancy).
- Diagnostics downloads skip dense chart series and never touch the live Matter node stack on brightness sync paths that could stall Home Assistant.

## 1.0.2

- Room controls use **Manual Hold** and **Manual Brightness Override** switches (state plus clear) instead of separate Active sensors and one-shot buttons.
- Removed the **Shutoff Catch-Up** sensor; scheduled turn-off status is on the **Brightness** sensor attributes and in diagnostics.
- The room **Light** control sets curve-relative brightness (mapped per fixture), not only on/off.

## 1.0.1

- Schedule brightness fades no longer re-send colour on every reconcile step, which prevented CCT/HS flip-flopping on dual-mode lights that were set to a color.
- Manual brightness overrides no longer expire at intermediate schedule anchors that keep the same target level (for example nautical dawn and sunrise both at minimum); overrides end when the curve level actually changes (for example the Morning fade).
- **Diagnostics** — Finish diagnostics downloads promptly by skipping live Matter node reads in Matter scale snapshots and returning a JSON-safe pack.

## 1.0.0

Daylight-aware room lighting for Home Assistant — editable day curves, per-room occupancy, and optional per-light colour.

- **Curve presets** — Named schedules from clock and solar events. Set brightness at each point, or fade to it. Optional scheduled shutoff per event.
- **Room policies** — Each room picks a preset, then chooses which lights run, how the sensor turns lights on or clears them, inactivity timeout, and whether to override shutoff.
- **Shared defaults** — Hold, fade, and inactivity live in Global Settings; blank room fields inherit.
- **Per-light ranges and colour** — Min/max brightness per fixture. Optional White (CCT), Color (HS), or Unset; colour steps at the event (no fade); only capable lights get colour.
- **Matter On Level** — Keeps On Level on the schedule when the entity is enabled, including while the light is off.
- **Manual control** — Manual on uses the current scheduled brightness. An explicit brightness change holds until the next scheduled point or off. Survives restarts.
- **Live schedule** — Chart in Global and Room settings; entities for the active point, next event, and hold / brightness-override controls.
- **Diagnostics** — Download a JSON pack from an entry or room device (no live Matter cluster reads while packing).
