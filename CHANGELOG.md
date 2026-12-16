# Changelog

## 1.0.0

Daylight-aware room lighting for Home Assistant — editable day curves, per-room occupancy, and optional per-light colour.

- **Curve presets** — Named schedules from clock and solar events. Set brightness at each point, or fade to it. Optional scheduled shutoff per event.
- **Room policies** — Each room picks a preset, then chooses which lights run, how the sensor turns lights on or clears them, inactivity timeout, and whether to override shutoff.
- **Shared defaults** — Hold, fade, and inactivity live in Global Settings; blank room fields inherit.
- **Per-light ranges and colour** — Min/max brightness per fixture. Optional White (CCT), Color (HS), or Unset; colour steps at the event (no fade); only capable lights get colour.
- **Matter On Level** — Keeps On Level on the schedule when the entity is enabled, including while the light is off.
- **Manual control** — Manual on uses the current scheduled brightness. An explicit brightness change holds until the next scheduled point or off. Survives restarts.
- **Live schedule** — Chart in Global and Room settings; entities for the active point, next event, holds, and shutoff catch-up when shutoff is configured.
- **Diagnostics** — Download a JSON pack from an entry or room device (no live Matter cluster reads while packing).
