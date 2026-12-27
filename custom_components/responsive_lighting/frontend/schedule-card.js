const stylesheet = `
  :host {
    display: block;
    color: var(--primary-text-color, #24272b);
    --curve-color: var(--primary-color, #2278ae);
    --sensor-on-fill: rgba(56, 152, 106, 0.24);
    --sensor-off-fill: rgba(196, 132, 48, 0.24);
    --sensor-both-fill: rgba(47, 116, 168, 0.22);
    --chart-line: color-mix(in srgb, var(--secondary-text-color, #55595e) 16%, transparent);
    --chart-label: var(--secondary-text-color, #55595e);
  }
  svg { display: block; width: 100%; height: auto; overflow: visible; }
  svg text { fill: var(--chart-label); font-size: 12px; }
  .gridline { stroke: var(--chart-line); stroke-width: 1; }
  .gridline.vertical { display: none; }
  .curve { fill: none; stroke: var(--curve-color); stroke-width: 2.25;
    stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
  .sensor-on { fill: var(--sensor-on-fill); }
  .sensor-off { fill: var(--sensor-off-fill); }
  .sensor-both { fill: var(--sensor-both-fill); }
  .scheduled-shutoff, .event line { stroke: var(--chart-label); stroke-dasharray: 2 3; }
  .event line { opacity: .65; }
  .event { cursor: pointer; outline: none; }
  .event.active line, .event:focus-visible line { opacity: 1; stroke-width: 2; }
  .event rect { fill: transparent; }
  .event .light-count { fill: var(--card-background-color, white); stroke: var(--chart-label); }
  .event .color-dot { stroke: var(--chart-label); stroke-width: 1; }
  .event text { font-size: 9px; font-weight: 600; }
  .tooltip { margin: 0 0 12px; padding: 8px 10px; border: 1px solid var(--chart-line);
    border-radius: 8px; font-size: .8rem; line-height: 1.4; }
  .tooltip p { margin: 3px 0; }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 14px;
    margin: 8px 0 12px;
    padding: 0;
    list-style: none;
    color: var(--chart-label);
    font-size: .75rem;
    line-height: 1.4;
  }
  .legend li { display: flex; gap: 6px; align-items: center; }
  .swatch { display: inline-block; width: 13px; height: 7px; box-sizing: border-box; }
  .swatch.brightness { border-top: 2px solid var(--curve-color); height: 2px; }
  .swatch.sensor-on { background: var(--sensor-on-fill); }
  .swatch.sensor-off { background: var(--sensor-off-fill); }
  .swatch.sensor-both { background: var(--sensor-both-fill); }
  .swatch.event-tick { border-top: 1px dashed var(--chart-label); height: 1px; }
  .swatch.scheduled-shutoff { border-top: 1px dashed var(--chart-label); height: 1px; opacity: .85; }
  .swatch.count-key { height: auto; text-align: center; font-weight: 600; }
  .swatch.color-key {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 1px solid var(--chart-label);
    background: conic-gradient(#f2a65a, #f7e7a1, #dce9f5, #f2a65a);
  }
`;

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function clampByte(value) {
  return Math.max(0, Math.min(255, Math.round(value)));
}

/** Approximate warm/cool white from CCT kelvin for chart dots. */
function kelvinCss(kelvin) {
  const temp = Number(kelvin) / 100;
  let red;
  let green;
  let blue;
  if (temp <= 66) {
    red = 255;
    green = 99.4708025861 * Math.log(temp) - 161.1195681661;
    blue = temp <= 19 ? 0 : 138.5177312231 * Math.log(temp - 10) - 305.0447927307;
  } else {
    red = 329.698727446 * (temp - 60) ** -0.1332047592;
    green = 288.1221695283 * (temp - 60) ** -0.0755148492;
    blue = 255;
  }
  return `rgb(${clampByte(red)}, ${clampByte(green)}, ${clampByte(blue)})`;
}

function describeColor(color) {
  if (!color?.color_mode || color.color_mode === "unset") return null;
  if (color.color_mode === "color_temp" && Number.isFinite(color.color_temp_kelvin)) {
    return `${color.color_temp_kelvin} K`;
  }
  if (color.color_mode === "hs" && Array.isArray(color.hs_color) && color.hs_color.length >= 2) {
    const [hue, saturation] = color.hs_color;
    return `HS ${hue}° / ${saturation}%`;
  }
  return null;
}

function colorCss(color) {
  if (!color?.color_mode || color.color_mode === "unset") return null;
  if (color.color_mode === "color_temp" && Number.isFinite(color.color_temp_kelvin)) {
    return kelvinCss(color.color_temp_kelvin);
  }
  if (color.color_mode === "hs" && Array.isArray(color.hs_color) && color.hs_color.length >= 2) {
    const [hue, saturation] = color.hs_color;
    return `hsl(${Number(hue)} ${Number(saturation)}% 50%)`;
  }
  return null;
}

function eventColor(events) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (colorCss(event.color)) return event.color;
    if (event.light_colors && typeof event.light_colors === "object") {
      for (const value of Object.values(event.light_colors)) {
        if (colorCss(value)) return value;
      }
    }
  }
  return null;
}

function chart(schedule) {
  const { minutes, brightness, ticks, tick_labels: labels } = schedule;
  const total = ticks?.at(-1);
  if (!Array.isArray(minutes) || !Array.isArray(brightness) ||
      !Number.isFinite(total) || total <= 0 || !Array.isArray(labels) ||
      minutes.length < 2 || minutes.length !== brightness.length) {
    return "";
  }

  const left = 36, right = 340, top = 7, bottom = 119;
  const x = (minute) => left + Math.min(total, Math.max(0, minute)) * (right - left) / total;
  const y = (level) => bottom - Math.min(100, Math.max(0, level)) * (bottom - top) / 100;
  const point = (minute, level) => `${x(minute).toFixed(2)},${y(level).toFixed(2)}`;
  const bands = (intervals, name) => (intervals ?? []).map(([from, to]) => `
    <rect class="${name}" x="${x(from)}" y="${top}" width="${x(to) - x(from)}" height="${bottom - top}"/>`);
  const horizontal = [0, 25, 50, 75, 100].map((level) => `
    <line class="gridline" x1="${left}" x2="${right}" y1="${y(level)}" y2="${y(level)}"/>
    <text x="${left - 5}" y="${y(level)}" text-anchor="end" dominant-baseline="central">${level}%</text>`);
  const vertical = ticks.map((minute, index) => `
    <line class="gridline vertical" x1="${x(minute)}" x2="${x(minute)}" y1="${top}" y2="${bottom}"/>
    <text x="${x(minute)}" y="137" text-anchor="${index === 0 ? "start" : index === ticks.length - 1 ? "end" : "middle"}">${escapeHtml(labels[index])}</text>`);
  const shutoffs = (schedule.shutoff_minutes ?? []).filter(Number.isFinite).map((minute) =>
    `<line class="scheduled-shutoff" x1="${x(minute)}" x2="${x(minute)}" y1="${top}" y2="${bottom}"/>`).join("");
  const eventMarkers = new Map();
  for (const event of schedule.event_points ?? []) {
    if (!eventMarkers.has(event.minute)) eventMarkers.set(event.minute, []);
    eventMarkers.get(event.minute).push(event);
  }
  let lastBadgeX = -Infinity;
  let badgeRow = 0;
  let lastColorX = -Infinity;
  let colorRow = 0;
  const marks = Array.from(eventMarkers, ([minute, events]) => {
    const position = x(minute);
    const color = eventColor(events);
    const colorLabel = describeColor(color);
    const label = events.map(({label, time, lights, color: eventColour}) => {
      const parts = [`${time} ${label}`];
      if (lights) parts.push(`${lights.length} ${lights.length === 1 ? "light" : "lights"}`);
      const colourText = describeColor(eventColour);
      if (colourText) parts.push(colourText);
      return parts.join(", ");
    }).join("; ");
    const lights = events.at(-1).lights;
    let badge = "";
    if (lights) {
      const badgeX = Math.max(left + 9, Math.min(right - 9, position));
      badgeRow = badgeX - lastBadgeX < 19 ? (badgeRow + 1) % 3 : 0;
      lastBadgeX = badgeX;
      const badgeY = top + 13 + badgeRow * 17;
      badge = `<g aria-hidden="true">
        <circle class="light-count" cx="${badgeX}" cy="${badgeY}" r="7"/>
        <text x="${badgeX}" y="${badgeY}" text-anchor="middle" dominant-baseline="central">${lights.length}</text>
      </g>`;
    }
    let colorDot = "";
    const fill = colorCss(color);
    if (fill) {
      const dotX = Math.max(left + 7, Math.min(right - 7, position));
      colorRow = dotX - lastColorX < 15 ? (colorRow + 1) % 3 : 0;
      lastColorX = dotX;
      const dotY = bottom - 10 - colorRow * 14;
      colorDot = `<circle class="color-dot" aria-hidden="true" cx="${dotX}" cy="${dotY}" r="5" fill="${escapeHtml(fill)}"/>`;
    }
    return `<g class="event" role="button" tabindex="0" aria-label="${escapeHtml(label)}" data-minute="${minute}"${colorLabel ? ` data-color="${escapeHtml(colorLabel)}"` : ""}>
      <line x1="${position}" x2="${position}" y1="${top}" y2="${bottom}"/>
      <rect x="${position - 6}" y="${top}" width="12" height="${bottom - top}"/>
      ${badge}
      ${colorDot}
    </g>`;
  }).join("");
  const curves = [];
  let segment = [];
  for (const [index, minute] of minutes.entries()) {
    if (Number.isFinite(brightness[index])) {
      segment.push(point(minute, brightness[index]));
    } else if (segment.length) {
      curves.push(segment);
      segment = [];
    }
  }
  if (segment.length) curves.push(segment);
  return `
    <svg viewBox="0 0 346 140" role="group" aria-label="Scheduled brightness through the day">
      ${bands(schedule.sensor_on_only, "sensor-on").join("")}
      ${bands(schedule.sensor_off_only, "sensor-off").join("")}
      ${bands(schedule.sensor_both, "sensor-both").join("")}
      ${horizontal.join("")}${vertical.join("")}${shutoffs}
      ${curves.map((points) => `<polyline class="curve" points="${points.join(" ")}"/>`).join("")}
      ${marks}
    </svg>`;
}

function legend(schedule) {
  const items = schedule.brightness?.some(Number.isFinite) ? [["brightness", "Brightness"]] : [];
  if (schedule.sensor_on_only?.length) items.push(["sensor-on", "Trigger Turn-On"]);
  if (schedule.sensor_off_only?.length) items.push(["sensor-off", "Trigger Turn-Off"]);
  if (schedule.sensor_both?.length) items.push(["sensor-both", "Turn-On & Turn-Off"]);
  if (schedule.event_points?.length) items.push(["event-tick", "Event"]);
  if (schedule.shutoff_minutes?.length) items.push(["scheduled-shutoff", "Schedule Turn-Off"]);
  if (schedule.event_points?.some((point) => point.lights)) items.push(["count-key", "Light Count"]);
  if (schedule.event_points?.some((point) => colorCss(point.color))) items.push(["color-key", "Event Colour"]);
  return `<ul class="legend" aria-label="Chart Legend">${items.map(([key, label]) =>
    `<li><span class="swatch ${key}" aria-hidden="true">${key === "count-key" ? "#" : ""}</span>${label}</li>`).join("")}</ul>`;
}

class ResponsiveLightingChart extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  set schedule(schedule) {
    this.shadowRoot.innerHTML = `<style>${stylesheet}</style>${chart(schedule)}${legend(schedule)}
      <div class="tooltip" role="status" hidden></div>`;
    const tooltip = this.shadowRoot.querySelector(".tooltip");
    const markers = [...this.shadowRoot.querySelectorAll(".event")];
    const select = (marker) => {
      for (const candidate of markers) candidate.classList.toggle("active", candidate === marker);
      const events = schedule.event_points.filter((event) => event.minute === Number(marker.dataset.minute));
      tooltip.innerHTML = events.map((event) => {
        const details = [];
        if (Number.isFinite(event.brightness)) details.push(`${event.brightness}% brightness`);
        const colourText = describeColor(event.color);
        if (colourText) details.push(`Colour: ${colourText}`);
        if (event.lights) {
          details.push(event.lights.length ? `Lights: ${event.lights.join(", ")}` : "No lights available");
        }
        if (event.sensor_on !== null) details.push(`Trigger Turn-On: ${event.sensor_on ? "On" : "Off"}`);
        if (event.sensor_off !== null) details.push(`Trigger Turn-Off: ${event.sensor_off ? "On" : "Off"}`);
        if (event.shutoff) details.push("Schedule Turn-Off: On");
        if (event.ignore_sensor_after_manual_off) details.push("Ignore Trigger After Manual Off: On");
        return `<div><strong>${escapeHtml(event.time)} · ${escapeHtml(event.label)}</strong>
          ${details.map((detail) => `<p>${escapeHtml(detail)}</p>`).join("")}</div>`;
      }).join("");
      tooltip.hidden = false;
    };
    for (const marker of markers) {
      marker.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          event.stopPropagation();
          select(marker);
        }
      });
    }
    const svg = this.shadowRoot.querySelector("svg");
    if (svg && markers.length) svg.addEventListener("click", (event) => {
      const marker = event.target.closest(".event");
      if (marker) {
        select(marker);
        return;
      }
      const point = svg.createSVGPoint();
      point.x = event.clientX;
      const position = point.matrixTransform(svg.getScreenCTM().inverse()).x;
      const distance = (marker) => Math.abs(Number(marker.querySelector("line").getAttribute("x1")) - position);
      select(markers.reduce((closest, marker) => distance(marker) < distance(closest) ? marker : closest));
    });
  }
}

function registerChart() {
  const registry = window.customElements;
  if (document.querySelector("home-assistant") &&
      !window.__haScopedRegistryReady && !registry.get("home-assistant")) {
    window.setTimeout(registerChart, 50);
    return;
  }
  if (!registry.get("responsive-lighting-chart")) {
    registry.define("responsive-lighting-chart", ResponsiveLightingChart);
  }
}

if (document.readyState === "loading" && !window.__haScopedRegistryReady) {
  document.addEventListener("DOMContentLoaded", registerChart, { once: true });
} else {
  registerChart();
}
