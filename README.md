# Responsive Lighting

Daylight-aware room lighting for Home Assistant. Build a brightness curve from clock and solar events, share it as a named preset, then decide per room how occupancy, switches, and optional per-light colour turn lights on and off.

## How it works

1. **Global Settings** — Shared fade / hold / timeout defaults, plus one or more **curve presets** (the day’s brightness points and optional scheduled shutoff).
2. **Rooms** — One entry per Home Assistant area. Pick a preset, choose one or more triggers, and tune which lights run and when a trigger may turn lights on or clear them.
3. **Live schedule** — Each room follows today’s curve. Manual on/off starts a timed hold; a hand-set brightness sticks while the room would stay lit. Matter On Level stays aligned when the fixture supports it.

## The Default curve

Global Settings ships a **Default** preset. Room Settings and Global’s Preset Schedule chart it the same way — brightness through the day, with sensor turn-on / clearing bands and event markers:

![Default schedule chart](images/default-curve.png)

*Preset Schedule chart for Default (solar times follow your Home Assistant location).*

## Compared with other Home Assistant lighting

Adaptive Lighting and Circadian Lighting are strong at continuous sun-position CCT. Flux is Home Assistant’s built-in timed CCT switch. Responsive Lighting focuses on an **editable day curve**, **per-room occupancy**, and a **chart you edit in the UI**.

| | Responsive Lighting | [Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) | [Circadian Lighting](https://github.com/claytonjn/hass-circadian_lighting) | [Flux](https://www.home-assistant.io/integrations/flux/) (built-in) | DIY blueprints |
| --- | :---: | :---: | :---: | :---: | :---: |
| Editable day curve (clock + solar) | Yes | — | — | Timed CCT | DIY |
| Schedule chart in the UI | Yes | — | — | — | — |
| Named presets across rooms | Yes | Profiles | Per switch | Per switch | DIY |
| Built-in occupancy / vacancy | Yes | Automations | Automations | — | DIY |
| Continuous circadian CCT | Optional | Yes | Yes | Yes | DIY |
| Scheduled shutoff | Yes | Automations | — | — | DIY |
| Matter On Level sync | Yes | — | — | — | Rare |

## Features

- **Curve presets** — Named day schedules from clock and solar events. Set brightness at each point, or fade to it. Optionally mark **Turn off lights at this event** for a scheduled shutoff; later sensor or manual activation uses that event’s brightness.
- **Optional colour / CCT** — Set **per light**: **White (CCT)**, **Color (HS)**, or **Unset** (keep that light’s previous colour). Only capable lights get colour; brightness-only fixtures still get brightness. Colour steps at the event — it does not fade between points.
- **Room policies** — Each room picks a preset, then chooses which lights run, whether the sensor turns lights on or clears them, inactivity timeout, and whether to override scheduled shutoff per event.
- **Shared defaults** — Hold, fade, and inactivity timeout live in Global Settings. Leave a room field blank to inherit them.
- **Per-light ranges and colour** — Expand any area light for min/max brightness (event brightness is a percent of that range) and optional colour when the fixture supports CCT or colour.
- **Matter On Level sync** — Keeps Matter On Level aligned with the schedule when the entity is enabled, including while the light is off.
- **Manual overrides** — A manual turn-on uses the current scheduled brightness. An explicit brightness change sticks while the room would stay lit under inactivity rules (clears on vacancy/timeout, Manual clear, or turning the light off). Survives restarts.
- **Live schedule view** — Each room’s editor charts today’s curve; entities report the active point, next event, and hold / brightness-override switches.
- **Diagnostics** — Download a JSON pack from an integration entry or room device (config, schedule preview, Matter calibration, shutoff status, activity trail, recent errors/warnings).

<!-- ha-marketplace:exclude-start -->
## Installation

Requires Home Assistant **2026.11.0** or later.

### Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=blankhaus&repository=responsive-lighting&category=integration)

1. Open the badge above, or go to **Settings → Marketplace → Add from link** and enter `blankhaus/responsive-lighting`.
2. Install **Responsive Lighting**, then restart when Home Assistant asks.
3. Add the integration:

   [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=responsive_lighting)

   Or go to **Settings → Devices & services → Add integration** and choose **Responsive Lighting**.

### Manual install

1. Copy [`custom_components/responsive_lighting`](custom_components/responsive_lighting) into `<config>/custom_components/responsive_lighting/`.
2. Restart Home Assistant.
3. Add the integration as above.

To update a manual install, replace the entire folder and restart. Room Settings uses versioned editor URLs; open it once after updating to refresh a stale Companion cache if needed.
<!-- ha-marketplace:exclude-end -->

## Configuration

Start with **Global Settings**, then add one entry per Home Assistant area. After the first entry, reload the app once so the room editor module is available. Use **Configure** on a room entry to open **Room Settings**.

### Global Settings

From the Responsive Lighting integration page, choose **Add entry → Global Settings**. Configure it from the same page afterward.

- **Shared Defaults** — Manual hold duration, brightness fade duration, and default inactivity timeout. Blank room fields inherit these.
- **Curve Presets** — Named event schedules. Built-in presets are **Default**, **Full**, and **Night**. Use **Editing Preset** to change one; **Add Preset** / **Delete Preset** manage the list.
- **Preset Schedule** — Chart and **Events** list for the preset you are editing. Set each point’s time, brightness, immediate vs transition, and curve shape. You can also set default sensor turn-on / clearing rules and **Turn off lights at this event**. Rooms may override those rules. Default has no bedtime shutoff — night relies on inactivity timeout.

### Rooms

Each room entry covers one area. **Room Settings** includes:

- **Curve Preset** — Which Global Settings curve this room follows.
- **Triggers** — One or more occupancy, door, or similar binary sensors. Each trigger chooses the state that counts, how long it must stay active, and how long it stays active after it clears. The room delay starts after every trigger is inactive.
- Hold, fade, and inactivity — Blank uses Global Settings defaults.
- **Lights** — Every fixture in the area is managed. Expand a light for min/max brightness (blank = 1–100%) and optional colour when the fixture supports CCT or colour.
- **Today’s Schedule** — Chart of the selected preset with this room’s policies applied.
- **Events** — Per-event room policies on top of the preset: which lights run, per-light colour under each selected capable fixture, **Turn on when trigger activates**, **Ignore trigger after a manual turn-off**, **Turn off after trigger clears**, inactivity timeout, and **Turn off lights at this event**. Brightness timing and fade shape stay on the preset. Chart markers follow configured turn-off events.

### Colour and CCT

Colour is optional and **per light**. It is **not** a full Adaptive Lighting replacement: brightness can fade between events; colour changes at the event with no interpolation. Any event can set colour for selected lights that support it — not only night events.

| Mode | What it does |
| --- | --- |
| **Unset** | Do not change colour for this light at this event. The last colour set for that light continues to apply. |
| **White (CCT)** | Colour temperature in kelvin, limited to the light’s reported min/max. |
| **Color (HS)** | Hue and saturation when the light supports HS / XY / RGB / RGBW / RGBWW. |

**Where to set it**

1. **Room Lights** — Optional default colour for a fixture.
2. **Room Events** — Under each checked light that supports colour, set White (CCT) or Color (HS) for that event. Unchecked or brightness-only lights hide colour controls.

**Apply rules**

- Resolution order: event per-light colour → room per-light colour (and legacy event-wide colour from older configs until re-saved).
- Capability-aware: CCT only if the entity supports `color_temp`; HS only for HS-compatible modes. Brightness-only and on/off fixtures get brightness only.
- Editors show a live colour swatch while you adjust CCT or HS.

#### Example: white by day, amber at night

1. In the room’s **Events**, open a daytime event and select the colour-capable lights you want.
2. Under each selected light, set **White (CCT)** around 4000–4500 K (or your preferred white).
3. On evening / night events, set those lights to **Color (HS)** with a warm amber hue (for example hue near 30°, moderate saturation).
4. Leave intermediate events **Unset** for a light if it should keep the previous colour while only brightness changes.
5. Optionally expand individual lights under **Lights** to pin a fixture’s default white or colour.

### Example: sensor lighting after 5 a.m.

1. In **Global Settings**, edit the room’s curve preset. Add a **Clock Time** event at 05:00 if needed. Set **Sunrise** **Brightness Change** to **Immediate** so the overnight level holds until sunrise.
2. In that room’s **Events**, turn off **Turn on when trigger activates** at **Night** and **Midnight**.
3. Enable **Turn on when trigger activates** on the 05:00 event and later events where you want the trigger active.

The first fresh trigger activation after 05:00 can then turn the room lights on.

### Ignore trigger after a manual turn-off

Enable **Ignore trigger after a manual turn-off** on an event when you want a manual lights-off during that period to keep the trigger from turning lights back on. The trigger can still turn lights on for a first arrival. After you turn the lights off, it will not turn them on again until the next event. Vacancy timeout and scheduled shutoff do not start this. Turning the lights on again ends it. The next event only re-enables the trigger; it does not turn lights on by itself.

### Scheduled shutoff (when configured)

Enable **Turn off lights at this event** on a preset or room event. At that event the room lights turn off. Brightness on the same event still defines the level used when lights later turn back on from a trigger or a manual switch (for example 1% night brightness is not treated as off). Default has no bedtime shutoff — night relies on inactivity timeout.

The schedule chart draws a dashed marker on turn-off events. After a restart or while fixtures are unavailable, the controller still applies a due **Turn off lights at this event**; status is on **Active Event** attributes (`scheduled_turn_off_status`: `done` / `pending` / `missed`) and in diagnostics.

Vacancy and inactivity timeouts still clear lights when room policies allow; scheduled turn-off is separate from **Turn off after trigger clears**.

## Concepts

| Term | Meaning |
| --- | --- |
| **Preset** | A named Global Settings curve: event times, brightness, and fade shape. Rooms share presets. |
| **Policy** | Per-room, per-event rules on top of the preset: which lights run, per-light colour, sensor turn-on / vacancy shutoff, inactivity timeout, and optional scheduled shutoff. |
| **Override** | A manual brightness change that sticks while the room would stay lit; clears on vacancy/timeout, Manual clear, or turning the light off. Survives restarts. |
| **Hold** | After you turn lights on or off yourself, normal sensor power rules pause until the hold ends (or you clear it). |
| **Colour Unset** | No colour change for that light at this event; prior colour for the light remains in effect. |
| **Matter On Level** | On Matter lights with an enabled On Level entity, keeps that level aligned with the schedule so plain turn-ons land on the curve. |
| **Missing-preset repair** | Home Assistant repair when a room has no usable curve preset — pick a preset in Room Settings and reload. |
| **Estimated solar** | When location cannot resolve a solar event (for example polar day/night), the schedule falls back to fixed local times and marks them as estimated. |

## Entities

Each room appears under **Integration entries** with a **Responsive Lighting** device in its area.

| Control / entity | Role |
| --- | --- |
| **Light** | On/off and curve-relative brightness for managed lights (including lights selected only on individual events). The percent is mapped through each fixture’s min/max. |
| **Active Event** / **Next Event** | Where the curve is now and what comes next (policy and shutoff details on Active Event attributes) |
| **Manual** | Switch: on while hold and/or a brightness override is active; turn off to clear both and resume the schedule |
| Diagnostic lights | One control per configured light (same name), under Diagnostics |

For a support dump, open the room entry or device menu and choose **Download diagnostics**.

## Troubleshooting

**Lights ignore colour.** Colour is capability-aware. CCT needs `color_temp`; HS needs HS/XY/RGB-family support. Check supported colour modes in Developer Tools. Unset events do not change colour.

**Colour jumps instead of fading.** Expected. Brightness can transition between events; colour applies as a step at the event that sets it.

**Matter turn-ons miss the schedule.** Confirm the light’s On Level number entity is enabled and online. A failed sync raises a repair; fix the device, then let the next successful write clear it.

**Room will not start / missing curve preset.** Open Room Settings, choose a **Curve Preset**, save, and reload the integration if a repair is still open.

**Solar times look wrong at high latitude.** When Astral cannot resolve an event, the schedule uses estimated fallback times. Check latitude/longitude and time zone.

**Editor blank after update.** Open Room Settings once after updating; versioned asset URLs recover a stale Companion cache. After the first install, reload the app once so the editor module registers.

## Support

If Responsive Lighting helps your home, you can support Blankhaus on [Ko-fi](https://ko-fi.com/blankhaus).

[![Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/blankhaus)

© 2026 Blankhaus Ltd.
