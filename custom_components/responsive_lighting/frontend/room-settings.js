const ON_LABEL = "Turn on when trigger activates";
const OFF_LABEL = "Turn off after trigger clears";
const SHUTOFF_LABEL = "Turn off lights at this event";
const IGNORE_SENSOR_LABEL = "Ignore trigger after a manual turn-off";
const IGNORE_SENSOR_HELP = "The trigger will not turn lights on again until the next event.";
const CLOCK = "clock";
const SENSOR_FIELDS = { sensor_on: ON_LABEL, vacancy_off: OFF_LABEL };
const SHAPES = { linear: "Linear", tanh: "Tanh", reverse_tanh: "Reverse Tanh", s_curve: "S-Curve" };
const COLOR_MODES = { unset: "Unset", color_temp: "White (CCT)", hs: "Color" };
const DEFAULT_KELVIN = 2700;
const DEFAULT_HS = [30, 60];
const styles = `
  :host{display:block;color:var(--primary-text-color);min-width:0}
  h2{margin:0 0 10px;font-size:1.1rem;font-weight:600}
  h3{margin:0;font-size:1rem;font-weight:600}
  section+section{margin-top:24px;padding-top:20px;border-top:1px solid var(--divider-color)}
  section>p{margin:0 0 12px}
  p,.help,dt{color:var(--secondary-text-color)}
  .help{display:block;font-size:.82rem;line-height:1.35;margin-top:4px}
  .title-row h2{margin:0}
  .stack{display:grid;gap:12px}
  .fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr));gap:12px 16px}
  label.field,ha-selector{display:block;min-width:0}
  .entity{margin-block:0}
  label.field>span{display:block;font-size:var(--ha-font-size-m,1rem);font-weight:400;margin-bottom:4px;
    color:var(--primary-text-color)}
  input:not([type=checkbox]):not([type=range]),select{box-sizing:border-box;width:100%;min-height:40px;
    border:1px solid var(--divider-color);border-radius:var(--ha-border-radius-sm,6px);padding:7px 9px;
    color:var(--primary-text-color);background:var(--card-background-color);font:inherit;color-scheme:light dark}
  input:focus,select:focus,button:focus-visible{outline:2px solid var(--primary-color);outline-offset:1px}
  .toggle{display:flex;gap:9px;align-items:center;min-height:34px;font-size:.92rem}
  input[type=checkbox]{appearance:none;flex:none;width:34px;height:20px;border-radius:10px;margin:0;
    background:var(--divider-color);position:relative;cursor:pointer}
  input[type=checkbox]::before{position:absolute;content:"";width:14px;height:14px;top:3px;left:3px;
    border-radius:50%;background:var(--primary-text-color);transition:transform .12s}
  input[type=checkbox]:checked{background:var(--primary-color)}
  input[type=checkbox]:checked::before{transform:translateX(14px);background:var(--text-primary-color,#fff)}
  [hidden]{display:none!important}
  .events{display:grid;gap:10px}
  article{border:1px solid var(--divider-color);border-radius:var(--ha-border-radius-md,10px);padding:10px 12px}
  .event-head,.actions{display:flex;gap:4px;align-items:center;justify-content:space-between;min-width:0}
  .event-head h3{overflow-wrap:anywhere}
  .actions{flex-wrap:wrap;justify-content:flex-end;margin-left:auto}
  .title-row .actions{gap:8px}
  button{border:0;border-radius:var(--ha-border-radius-md,8px);padding:7px 8px;min-height:34px;
    background:transparent;color:var(--primary-color);font:inherit;font-size:.85rem;font-weight:500;cursor:pointer}
  button:hover{background:var(--secondary-background-color)}
  button:disabled{visibility:hidden}
  button.add{margin-top:8px;padding-inline:12px;background:var(--secondary-background-color)}
  .facts{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:5px 12px;margin:8px 0 0;font-size:.82rem}
  dt,dd{margin:0;overflow-wrap:anywhere}
  dd{text-align:end}
  .edit{border-top:1px solid var(--divider-color);padding-top:10px;margin-top:12px}
  .edit .entity{margin-block:10px}
  .edit .rules{margin-top:10px}
  .title-row{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}
  .chart{margin-top:10px}
  .solar-estimate{margin:0 0 10px;padding:10px 12px;border:1px solid var(--warning-color,#b8821a);
    border-radius:var(--ha-border-radius-md,10px);
    background:color-mix(in srgb,var(--warning-color,#b8821a) 14%,transparent);
    font-size:.85rem;line-height:1.4}
  .solar-estimate strong{display:block;margin:0 0 4px;color:var(--primary-text-color)}
  .solar-estimate p{margin:0 0 8px}
  .solar-estimate ul{margin:0;padding-left:1.15rem}
  .solar-estimate li{margin:2px 0}
  .error{color:var(--error-color);font-size:.85rem;margin-top:6px}
  .foot{display:flex;justify-content:flex-end;margin-top:8px}
  .unit-field{display:flex;flex-direction:column;gap:4px;min-width:0}
  .unit-field .caption{display:block;font-size:var(--ha-font-size-m,1rem);font-weight:400;
    color:var(--primary-text-color);margin:0}
  .unit-control{display:flex;align-items:center;min-width:0;border:1px solid var(--divider-color);
    border-radius:var(--ha-border-radius-sm,6px);background:var(--card-background-color);overflow:hidden}
  .unit-control:focus-within{outline:2px solid var(--primary-color);outline-offset:1px}
  .unit-control input{border:0;border-radius:0;min-height:38px;box-shadow:none;outline:none}
  .unit-control input:focus{outline:none}
  .unit-affix{flex:none;padding:0 10px;color:var(--secondary-text-color);font-size:.9rem}
  .slider-field,.range-slider{display:grid;gap:6px;min-width:0}
  .slider-field .caption,.range-slider .caption{display:flex;justify-content:space-between;gap:8px;
    align-items:baseline;margin:0}
  .slider-field .caption{font-size:var(--ha-font-size-m,1rem);font-weight:400;color:var(--primary-text-color)}
  .slider-field .caption .value{font-weight:600}
  .range-slider .caption{font-size:.82rem;font-weight:400;color:var(--secondary-text-color)}
  .range-slider .caption .value{color:var(--primary-text-color);font-weight:600}
  .visually-hidden{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
    clip:rect(0,0,0,0);white-space:nowrap;border:0}
  .slider-field input[type=range]{width:100%;accent-color:var(--primary-color)}
  .range-slider{padding:2px 0 4px}
  .range-track{position:relative;height:28px;margin:2px 0 4px;
    --range-low:0%;--range-high:100%;
    background:linear-gradient(to right,
      var(--disabled-color,var(--divider-color)) 0,
      var(--disabled-color,var(--divider-color)) var(--range-low),
      var(--primary-color) var(--range-low),
      var(--primary-color) var(--range-high),
      var(--disabled-color,var(--divider-color)) var(--range-high),
      var(--disabled-color,var(--divider-color)) 100%);
    background-position:center;background-size:100% 4px;background-repeat:no-repeat;
    border-radius:999px}
  .range-track input[type=range]{position:absolute;inset:0;width:100%;margin:0;background:none;
    pointer-events:none;accent-color:var(--primary-color);-webkit-appearance:none;appearance:none;z-index:1}
  .range-track input[data-bound="max"]{z-index:2}
  .range-track input[type=range]::-webkit-slider-runnable-track{height:4px;background:transparent}
  .range-track input[type=range]::-moz-range-track{height:4px;background:transparent}
  .range-track input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;
    pointer-events:auto;width:18px;height:18px;border-radius:50%;border:2px solid var(--card-background-color,#fff);
    background:var(--primary-color);box-shadow:0 0 0 1px var(--divider-color);cursor:pointer;margin-top:-7px}
  .range-track input[type=range]::-moz-range-thumb{pointer-events:auto;width:18px;height:18px;
    border-radius:50%;border:2px solid var(--card-background-color,#fff);background:var(--primary-color);
    box-shadow:0 0 0 1px var(--divider-color);cursor:pointer}
  .lights{display:grid;gap:8px;margin:16px 0 0}
  .lights>h3{margin:0;font-size:1rem;font-weight:600}
  .lights ha-expansion-panel{margin:0}
  .event-lights{margin-top:10px}
  .event-lights>h3{margin:0 0 8px;font-size:.95rem;font-weight:600}
  .light-picks{display:grid;gap:6px}
  .light-pick{display:grid;gap:6px}
  .light-picks label{display:flex;gap:8px;align-items:center;font-size:.9rem}
  .light-picks input[type=checkbox]{appearance:auto;width:16px;height:16px;border-radius:3px;
    background:transparent;flex:none}
  .light-picks input[type=checkbox]::before{content:none}
  .light-pick .color-fields{margin-left:24px}
  .color-fields{display:grid;gap:10px;margin-top:8px}
  .color-fields .help{margin-top:0}
  .color-heading{display:flex;align-items:center;gap:8px;min-width:0}
  .color-heading .field{flex:1;min-width:0;margin:0}
  .color-swatch{flex:none;width:22px;height:22px;border-radius:4px;
    border:1px solid var(--divider-color);background:transparent;box-sizing:border-box}
  .light-color{margin-top:10px;padding-top:8px;border-top:1px solid var(--divider-color)}
`;

function escape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function clock(value) {
  return value?.endsWith(":00") && value.length === 8 ? value.slice(0, 5) : value;
}

function normalizeClockTime(value) {
  if (value == null || value === "") return value;
  const text = String(value).trim();
  const match = text.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
  if (!match) return text;
  const hours = match[1].padStart(2, "0");
  const minutes = match[2];
  const seconds = (match[3] || "00").padStart(2, "0");
  return `${hours}:${minutes}:${seconds}`;
}

function newPresetId() {
  // crypto.randomUUID is secure-context only; HA is often opened over plain HTTP on LAN.
  if (typeof crypto?.getRandomValues === "function") {
    const bytes = new Uint8Array(6);
    crypto.getRandomValues(bytes);
    return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  }
  return `preset${Date.now().toString(16).slice(-8)}`;
}

function labelFor(row, anchors) {
  if (row.anchor === CLOCK) return row.name?.trim() || clock(row.time) || "Clock Time";
  return anchors[row.anchor] ?? row.anchor;
}

let fieldIdSeq = 0;

function nextFieldId(prefix) {
  fieldIdSeq += 1;
  return `rl-${prefix}-${fieldIdSeq}`;
}

function field(label, input, help) {
  return `<label class="field"><span>${escape(label)}</span>${input}
    ${help ? `<span class="help">${escape(help)}</span>` : ""}</label>`;
}

function choice(key, label, options, value) {
  const placeholder = value == null ? '<option value="" selected disabled>Select a target</option>' : "";
  return field(label, `<select data-key="${key}">${placeholder}${Object.entries(options).map(([id, text]) =>
    `<option value="${escape(id)}" ${id === value ? "selected" : ""}>${escape(text)}</option>`).join("")}</select>`);
}

function inputs(key, label, type, value, attributes = "", help) {
  const mode = type === "number" ? ' inputmode="decimal"' : "";
  return field(label, `<input type="${type}" data-key="${key}" value="${escape(value)}" ${attributes}${mode}>`, help);
}

function unitField({ key, label, value, min, max, step, unit, fallback }) {
  const inputId = nextFieldId(key);
  const unitId = unit ? `${inputId}-unit` : "";
  const fallbackId = fallback != null && fallback !== "" ? `${inputId}-fallback` : "";
  const describedBy = [unitId, fallbackId].filter(Boolean).join(" ");
  const fallbackText = fallbackId
    ? `Blank uses ${escape(fallback)}${unit ? ` ${escape(unit)}` : ""}`
    : "";
  return `<div class="unit-field" data-unit-field="${escape(key)}">
    ${label ? `<label class="caption" for="${escape(inputId)}">${escape(label)}</label>` : ""}
    <div class="unit-control">
      <input id="${escape(inputId)}" type="number" data-key="${escape(key)}" value="${escape(value ?? "")}"
        min="${min}" max="${max}" step="${step}" placeholder="${escape(fallback ?? "")}"
        inputmode="decimal"${label ? "" : ` aria-label="${escape(key)}"`}${
          describedBy ? ` aria-describedby="${escape(describedBy)}"` : ""}>
      ${unit ? `<span id="${escape(unitId)}" class="unit-affix">${escape(unit)}</span>` : ""}
    </div>
    ${fallbackId ? `<span id="${escape(fallbackId)}" class="visually-hidden">${fallbackText}</span>` : ""}
  </div>`;
}

function percentSlider({
  key, label, value, min = 1, max = 100, step = 1, help,
  labelAttr = "data-brightness-label", valueSuffix = "%", valueText = "percent",
}) {
  const level = value ?? Math.round((min + max) / 2);
  const inputId = nextFieldId(key);
  const helpId = help ? `${inputId}-help` : "";
  const display = `${level}${valueSuffix}`;
  const spoken = valueSuffix === "%" ? `${level} percent` : `${level}${valueSuffix === " K" ? " kelvin" : valueSuffix === "°" ? " degrees" : ""}`;
  return `<div class="slider-field">
    <div class="caption">
      <label for="${escape(inputId)}">${escape(label)}</label>
      <strong class="value" ${labelAttr} aria-hidden="true">${escape(display)}</strong>
    </div>
    <input id="${escape(inputId)}" type="range" data-key="${escape(key)}" min="${min}" max="${max}"
      step="${step}" value="${escape(level)}" data-value-suffix="${escape(valueSuffix)}"
      aria-valuetext="${escape(spoken)}"${
        helpId ? ` aria-describedby="${escape(helpId)}"` : ""}>
    ${help ? `<span class="help" id="${escape(helpId)}">${escape(help)}</span>` : ""}
  </div>`;
}

function brightnessSlider(value) {
  return percentSlider({
    key: "brightness",
    label: "Brightness",
    value: value ?? 50,
    help: "Percent of each light’s min–max range.",
  });
}

function colorLabel(color) {
  if (!color?.color_mode || color.color_mode === "unset") return "Unset";
  if (color.color_mode === "color_temp") {
    return `${color.color_temp_kelvin ?? DEFAULT_KELVIN} K`;
  }
  if (color.color_mode === "hs") {
    const [hue, saturation] = color.hs_color || DEFAULT_HS;
    return `HS ${hue}° / ${saturation}%`;
  }
  return "Unset";
}

function clampByte(value) {
  return Math.max(0, Math.min(255, Math.round(value)));
}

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

function colorCss(color) {
  if (!color?.color_mode || color.color_mode === "unset") return null;
  if (color.color_mode === "color_temp" && Number.isFinite(Number(color.color_temp_kelvin))) {
    return kelvinCss(color.color_temp_kelvin);
  }
  if (color.color_mode === "hs" && Array.isArray(color.hs_color) && color.hs_color.length >= 2) {
    const [hue, saturation] = color.hs_color;
    return `hsl(${Number(hue)} ${Number(saturation)}% 50%)`;
  }
  return null;
}

function lightSupportsColor(capabilities) {
  return Boolean(capabilities?.supports_color_temp || capabilities?.supports_hs);
}

function clampKelvin(value, capabilities) {
  const minK = Number(capabilities?.min_color_temp_kelvin);
  const maxK = Number(capabilities?.max_color_temp_kelvin);
  const low = Number.isFinite(minK) ? minK : 1500;
  const high = Number.isFinite(maxK) ? maxK : 10000;
  const kelvin = Number.isFinite(Number(value)) ? Number(value) : DEFAULT_KELVIN;
  return Math.min(high, Math.max(low, kelvin));
}

function colorFields({ color, scope = "light", entityId = "", capabilities } = {}) {
  const tempSupported = Boolean(capabilities?.supports_color_temp);
  const hsSupported = Boolean(capabilities?.supports_hs);
  if (!tempSupported && !hsSupported) return "";
  let mode = color?.color_mode === "color_temp" || color?.color_mode === "hs"
    ? color.color_mode : "unset";
  if (mode === "color_temp" && !tempSupported) mode = hsSupported ? "hs" : "unset";
  if (mode === "hs" && !hsSupported) mode = tempSupported ? "color_temp" : "unset";
  const minK = Number.isFinite(Number(capabilities?.min_color_temp_kelvin))
    ? Number(capabilities.min_color_temp_kelvin) : 1500;
  const maxK = Number.isFinite(Number(capabilities?.max_color_temp_kelvin))
    ? Number(capabilities.max_color_temp_kelvin) : 10000;
  const kelvin = clampKelvin(color?.color_temp_kelvin ?? DEFAULT_KELVIN, capabilities);
  const [hue, saturation] = color?.hs_color || DEFAULT_HS;
  const modeOptions = { unset: "Unset" };
  if (tempSupported) modeOptions.color_temp = "White (CCT)";
  if (hsSupported) modeOptions.hs = "Color";
  const preview = mode === "color_temp"
    ? colorCss({ color_mode: "color_temp", color_temp_kelvin: kelvin })
    : mode === "hs"
      ? colorCss({ color_mode: "hs", hs_color: [hue, saturation] })
      : null;
  const scopeAttr = entityId
    ? ` data-color-scope="${escape(scope)}" data-color-entity="${escape(entityId)}"`
    : ` data-color-scope="${escape(scope)}"`;
  return `<div class="color-fields"${scopeAttr}>
    <div class="color-heading">
      ${choice("color_mode", "Color", modeOptions, mode)}
      <span class="color-swatch" data-color-swatch aria-hidden="true"
        style="${preview ? `background:${escape(preview)}` : ""}"></span>
    </div>
    ${mode === "color_temp" ? percentSlider({
      key: "color_temp_kelvin",
      label: "Colour Temperature",
      value: kelvin,
      min: minK,
      max: maxK,
      step: 50,
      labelAttr: "data-kelvin-label",
      valueSuffix: " K",
    }) : ""}
    ${mode === "hs" ? `
      ${percentSlider({
        key: "hs_hue", label: "Hue", value: hue, min: 0, max: 360, step: 1,
        labelAttr: "data-hue-label", valueSuffix: "°",
      })}
      ${percentSlider({
        key: "hs_saturation", label: "Saturation", value: saturation, min: 0, max: 100, step: 1,
        labelAttr: "data-sat-label", valueSuffix: "%",
      })}` : ""}
  </div>`;
}

function brightnessRangeSlider(entityId, minValue, maxValue, roomMin, roomMax) {
  const low = minValue ?? roomMin;
  const high = maxValue ?? roomMax;
  const lowPct = ((low - 1) / 99) * 100;
  const highPct = ((high - 1) / 99) * 100;
  const groupId = nextFieldId("range");
  const captionId = `${groupId}-caption`;
  const valueId = `${groupId}-value`;
  const minId = `${groupId}-min`;
  const maxId = `${groupId}-max`;
  return `<div class="range-slider" data-light-range-slider="${escape(entityId)}"
      style="--range-low:${lowPct}%;--range-high:${highPct}%">
    <div class="caption" id="${escape(captionId)}">
      <span>Brightness Range</span>
      <strong class="value" data-range-label id="${escape(valueId)}">${escape(low)}–${escape(high)}%</strong>
    </div>
    <div class="range-track" role="group" aria-labelledby="${escape(captionId)}"
      aria-describedby="${escape(valueId)}">
      <input id="${escape(minId)}" type="range" data-light-range="${escape(entityId)}" data-bound="min"
        min="1" max="100" step="1" value="${escape(low)}" aria-label="Minimum Brightness"
        aria-valuetext="${escape(low)} percent">
      <input id="${escape(maxId)}" type="range" data-light-range="${escape(entityId)}" data-bound="max"
        min="1" max="100" step="1" value="${escape(high)}" aria-label="Maximum Brightness"
        aria-valuetext="${escape(high)} percent">
    </div>
  </div>`;
}

function toggle(key, label, enabled) {
  return `<label class="toggle"><input type="checkbox" role="switch" data-key="${key}" ${enabled ? "checked" : ""}>${escape(label)}</label>`;
}

class ResponsiveLightingSettings extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._open = new Set();
    this._lightOpen = new Set();
    this._sequence = 0;
  }

  set options(value) {
    if (this._options) return;
    this._options = value;
    this._preview = this._options.preview;
    this._start();
  }

  set value(value) {
    if (!this._draft) {
      this._draft = structuredClone(value ?? {});
      this._start();
    }
  }

  get value() { return this._draft; }

  set hass(value) {
    this._hass = value;
    for (const selector of this.shadowRoot.querySelectorAll("ha-selector, ha-area-picker")) selector.hass = value;
    this._start();
  }

  disconnectedCallback() { clearTimeout(this._timer); }

  _start() {
    if (!this._hass || !this._draft || !this._options || this._started) return;
    this._started = true;
    const { defaults, fields, guarded, globalValues, new: isNew } = this._options;
    const draft = this._draft;
    draft.light_ranges ??= {};
    if (defaults) {
      draft.presets = structuredClone(draft.presets || this._options.presets || []);
      if (!draft.presets.length) {
        draft.presets = [{ id: "default", name: "Default", triggers: structuredClone(this._preview.events || []) }];
      }
      draft.editing_preset_id = draft.editing_preset_id || draft.presets[0].id;
      const editing = draft.presets.find((preset) => preset.id === draft.editing_preset_id) || draft.presets[0];
      draft.editing_preset_id = editing.id;
      draft.triggers = structuredClone(editing.triggers || this._preview.events || []);
    } else {
      draft.preset_id ||= this._options.presets?.[0]?.id || "default";
      draft.triggers = structuredClone(this._preview.events || []);
    }
    for (const row of draft.triggers || []) {
      if (row.anchor === CLOCK && row.time) row.time = normalizeClockTime(row.time);
    }
    const roomFields = defaults ? "" : `
      ${isNew ? '<div class="entity" data-room-picker></div>' : ""}
      <div class="entity" data-preset></div>
      <div data-sensors></div>`;
    const numbers = Object.entries({...fields, ...(draft.turn_off === "timeout" ? {timeout_minutes: guarded.timeout_minutes} : {}),
      ...(draft.turn_off === "door_closed" ? {door_close_seconds: guarded.door_close_seconds} : {})})
      .filter(([key]) => key !== "day_vacancy_minutes" || draft.turn_off !== "door_closed")
      .map(([key, [label, min, max, step, unit]]) => unitField({
        key, label, value: draft[key], min, max, step, unit,
        fallback: defaults ? undefined : globalValues[key],
      })).join("");
    const scheduleTitle = defaults ? "Preset Schedule" : "Today’s Schedule";
    const presetSection = defaults ? `
      <section aria-label="Curve Presets">
        <div class="title-row">
          <h2>Curve Presets</h2>
          <div class="actions">
            <button type="button" data-action="delete-preset">Delete Preset</button>
            <button type="button" data-action="add-preset">Add Preset</button>
          </div>
        </div>
        <div class="fields" data-preset-fields></div>
      </section>` : "";
    const eventsSection = `
      <section aria-label="Schedule">
        <div class="title-row"><h2>${scheduleTitle}</h2></div>
        <div class="chart">
          <div class="solar-estimate" hidden role="status"></div>
          <responsive-lighting-chart></responsive-lighting-chart>
        </div>
        <div class="error" hidden role="status"></div>
      </section>
      <section aria-label="Events"><div class="title-row"><h2>Events</h2></div>
        <div class="events"></div>
        ${defaults ? '<button type="button" class="add" data-action="add">Add Event</button>' : ""}
      </section>`;
    this.shadowRoot.innerHTML = `<style>${styles}</style>
      <section data-room><h2>${defaults ? "Shared Defaults" : "Room Setup"}</h2>
        <div class="stack">
          ${defaults ? "" : roomFields}
          <div class="fields">${numbers}</div>
        </div>
        ${defaults ? "" : '<div data-light-list></div>'}
      </section>
      ${presetSection}
      ${eventsSection}`;
    this._root = this.shadowRoot;
    this._graph = this._root.querySelector("responsive-lighting-chart");
    this._events = this._root.querySelector(".events");
    this._error = this._root.querySelector(".error");
    this._plot();
    if (defaults) {
      this._renderPresetFields();
      this._renderEvents();
    } else {
      this._renderPresetSelect();
      if (isNew) this._attachAreaPicker(draft);
      this._renderSensors();
      this._renderLightList();
      this._renderEvents();
    }
    this._root.addEventListener("change", (event) => this._change(event));
    this._root.addEventListener("input", (event) => this._input(event));
    this._root.addEventListener("click", (event) => this._action(event));
    // Publish the hydrated draft (including triggers) so Save keeps event light edits.
    this._changed();
  }

  _presetOptions() {
    return this._preview?.presets || this._options.presets || this._draft.presets || [];
  }

  _renderPresetSelect() {
    const host = this._root?.querySelector("[data-preset]");
    if (!host) return;
    const presets = this._presetOptions();
    const options = Object.fromEntries(presets.map((preset) => [preset.id, preset.name]));
    if (!Object.keys(options).length) {
      host.innerHTML = `<p class="help">Add a curve preset in Global Settings first.</p>`;
      return;
    }
    host.innerHTML = choice("preset_id", "Curve Preset", options, this._draft.preset_id);
  }

  _renderPresetFields() {
    const host = this._root?.querySelector("[data-preset-fields]");
    if (!host) return;
    const presets = this._draft.presets || [];
    const editing = presets.find((preset) => preset.id === this._draft.editing_preset_id) || presets[0];
    if (!editing) {
      host.innerHTML = "";
      return;
    }
    const options = Object.fromEntries(presets.map((preset) => [preset.id, preset.name]));
    host.innerHTML = `
      ${choice("editing_preset_id", "Editing Preset", options, editing.id)}
      ${inputs("preset_name", "Preset Name", "text", editing.name, "required")}
    `;
    const del = this._root.querySelector('[data-action="delete-preset"]');
    if (del) del.disabled = presets.length <= 1;
  }

  _syncEditingPreset() {
    if (!this._options.defaults || !Array.isArray(this._draft.presets)) return;
    const editing = this._draft.presets.find((preset) => preset.id === this._draft.editing_preset_id);
    if (editing) editing.triggers = structuredClone(this._draft.triggers || []);
  }

  _selectPreset(presetId) {
    this._syncEditingPreset();
    const preset = this._draft.presets.find((item) => item.id === presetId) || this._draft.presets[0];
    this._draft.editing_preset_id = preset.id;
    this._draft.triggers = structuredClone(preset.triggers || []);
    this._open.clear();
    this._renderPresetFields();
    this._renderEvents();
  }

  _areaLightOptions() {
    return this._preview?.area_lights || this._options.areaLights || [];
  }

  _roomRange() {
    return [1, 100];
  }

  _lightLabel(light) {
    const device = light.device_name || light.name;
    return { device, entity: light.name, showEntity: Boolean(light.device_name) && light.device_name !== light.name };
  }

  _renderLightList() {
    const host = this._root?.querySelector("[data-light-list]");
    if (!host) return;
    const lights = this._areaLightOptions();
    const ranges = this._draft.light_ranges || {};
    const colors = this._draft.light_colors || {};
    const signature = JSON.stringify({
      lights: lights.map((light) => [
        light.entity_id, light.device_name, light.name,
        light.supports_color_temp, light.supports_hs,
        light.min_color_temp_kelvin, light.max_color_temp_kelvin,
      ]),
      ranges,
      colors,
    });
    if (signature === this._lightListSignature && host.childElementCount) return;
    this._lightListSignature = signature;
    const [roomMin, roomMax] = this._roomRange();
    if (!lights.length) {
      host.innerHTML = `<div class="lights"><h3>Lights</h3>
        <p class="help">Choose a room with lights, or assign lights to this area in Home Assistant.</p></div>`;
      return;
    }
    const list = document.createElement("div");
    list.className = "lights";
    list.innerHTML = "<h3>Lights</h3>";
    for (const light of lights) {
      const { entity_id } = light;
      const bounds = ranges[entity_id] || {};
      const label = this._lightLabel(light);
      const panel = document.createElement("ha-expansion-panel");
      panel.outlined = true;
      panel.header = label.device;
      if (label.showEntity) panel.secondary = label.entity;
      panel.expanded = this._lightOpen.has(entity_id);
      panel.dataset.light = entity_id;
      const color = (this._draft.light_colors || {})[entity_id];
      const colorEditor = lightSupportsColor(light)
        ? `<div class="light-color" data-light-color="${escape(entity_id)}">
            ${colorFields({
              color,
              scope: "light",
              entityId: entity_id,
              capabilities: light,
            })}
          </div>`
        : "";
      panel.innerHTML = `${brightnessRangeSlider(
        entity_id, bounds.min, bounds.max, roomMin, roomMax,
      )}${colorEditor}`;
      const syncExpanded = (event) => {
        event.stopPropagation();
        const open = event.detail?.expanded ?? panel.expanded;
        if (open) this._lightOpen.add(entity_id);
        else this._lightOpen.delete(entity_id);
      };
      panel.addEventListener("expanded-will-change", syncExpanded);
      panel.addEventListener("expanded-changed", syncExpanded);
      list.append(panel);
    }
    host.replaceChildren(list);
  }

  _attachAreaPicker(draft) {
    const picker = document.createElement("ha-area-picker");
    picker.hass = this._hass;
    picker.label = "Room";
    picker.noAdd = true;
    picker.required = true;
    picker.excludeAreas = this._options.excludedAreas;
    picker.value = draft.area ?? undefined;
    picker.addEventListener("value-changed", (event) => {
      event.stopPropagation();
      draft.area = event.detail.value || null;
      draft.light_ranges = {};
      draft.light_colors = {};
      this._changed();
    });
    this._root.querySelector("[data-room-picker]").append(picker);
  }

  _sensorRows() {
    const rows = Array.isArray(this._draft.sensors) ? this._draft.sensors : [];
    if (rows.length) return rows;
    if (this._draft.sensor) {
      return [{ entity_id: this._draft.sensor, active_state: "on", on_seconds: 0, off_seconds: 0 }];
    }
    return [];
  }

  _sensorStateChoices(entityId) {
    const state = this._hass?.states?.[entityId];
    const kind = state?.attributes?.device_class;
    if (["door", "garage_door", "window", "opening"].includes(kind)) {
      return [["on", "Open"], ["off", "Closed"]];
    }
    if (["motion", "occupancy", "presence", "moving"].includes(kind)) {
      return [["on", "Detected"], ["off", "Clear"]];
    }
    return [["on", "On"], ["off", "Off"]];
  }

  _defaultSensorState() {
    return "on";
  }

  _renderSensors() {
    const host = this._root?.querySelector("[data-sensors]");
    if (!host) return;
    const rows = this._sensorRows();
    this._draft.sensors = rows;
    this._draft.sensor = rows[0]?.entity_id || null;
    host.innerHTML = `<div class="title-row"><h3>Triggers</h3>
      <button type="button" data-action="add-sensor">Add Trigger</button></div>
      ${rows.map((row, index) => {
        const choices = this._sensorStateChoices(row.entity_id);
        const active = row.active_state || this._defaultSensorState();
        return `<article class="sensor-row" data-sensor-index="${index}">
          <div class="entity" data-sensor-entity="${index}"></div>
          <label>Active State
            <select data-sensor-field="active_state" data-sensor-index="${index}">
              ${choices.map(([value, label]) => `<option value="${value}" ${value === active ? "selected" : ""}>${label}</option>`).join("")}
            </select>
          </label>
          <label>Active after (s)
            <input type="number" min="0" step="1" data-sensor-field="on_seconds" data-sensor-index="${index}" value="${row.on_seconds ?? 0}">
          </label>
          <label>Inactive after (s)
            <input type="number" min="0" step="1" data-sensor-field="off_seconds" data-sensor-index="${index}" value="${row.off_seconds ?? 0}">
          </label>
          <button type="button" data-action="remove-sensor" data-sensor-index="${index}">Remove</button>
        </article>`;
      }).join("")}`;
    rows.forEach((row, index) => {
      const base = host.querySelector(`[data-sensor-entity="${index}"]`);
      const selector = document.createElement("ha-selector");
      selector.hass = this._hass;
      selector.selector = { entity: { filter: [{ domain: "binary_sensor" }] } };
      selector.label = "Trigger";
      selector.value = row.entity_id || undefined;
      selector.addEventListener("value-changed", (event) => {
        event.stopPropagation();
        row.entity_id = event.detail.value || "";
        if (!row.active_state) row.active_state = this._defaultSensorState();
        this._draft.sensor = this._draft.sensors[0]?.entity_id || null;
        this._renderSensors();
        this._changed();
      });
      base.append(selector);
    });
  }

  _attachEntities(root, specs, source, changed) {
    for (const [key, label, domain, multiple, helper] of specs) {
      const base = root.querySelector(`[data-entity="${key}"]`);
      if (!base) continue;
      const selector = document.createElement("ha-selector");
      selector.hass = this._hass;
      selector.selector = { entity: { multiple, filter: [{ domain }] } };
      selector.label = label;
      selector.value = source[key] ?? (multiple ? [] : undefined);
      selector.required = key === "lights" && !root.matches?.("article");
      selector.helper = helper;
      selector.addEventListener("value-changed", (event) => {
        event.stopPropagation();
        source[key] = event.detail.value ?? (multiple ? [] : null);
        selector.value = source[key];
        changed();
      });
      base.append(selector);
    }
  }

  _rows() {
    return this._draft.triggers || this._preview.events || [];
  }

  _point(index) { return this._preview.schedule.event_points?.find((event) => event.index === index); }

  _renderEvents() {
    if (!this._events) return;
    const { anchors, defaults } = this._options;
    const rows = this._rows();
    this._events.innerHTML = rows.map((row, index) => {
      const editing = this._open.has(index);
      const actions = `<div class="actions">
        <button type="button" data-action="edit" aria-expanded="${editing}">${editing ? "Done" : "Edit"}</button>
        ${defaults && !editing ? `<button type="button" data-action="delete" aria-label="Delete Event">Delete</button>` : ""}</div>`;
      return `<article data-index="${index}">
        <div class="event-head"><h3>${escape(labelFor(row, anchors))}</h3>${actions}</div>
        <dl class="facts">${this._facts(row, index)}</dl>
        ${editing ? this._eventForm(row, index) : ""}</article>`;
    }).join("") || "<p>No events scheduled.</p>";
  }

  _sensorOn(row, key, marker) {
    return row[key] === "allow" ||
      (row[key] !== "block" && Boolean(marker?.[key === "sensor_on" ? "sensor_on_rule" : "sensor_off_rule"]));
  }

  _defaultDelay() {
    return this._preview.schedule.default_inactivity_minutes;
  }

  _lightsLabel(row, marker) {
    const names = new Map(this._areaLightOptions().map((light) => [
      light.entity_id, light.device_name || light.name,
    ]));
    // Prefer the draft row so checkbox edits show immediately, before preview returns.
    if (row.lights_mode === "override" && Array.isArray(row.lights) && row.lights.length) {
      return row.lights.map((id) => names.get(id) || id).join(", ");
    }
    if (row.lights_mode === "default") {
      const lights = this._areaLightOptions();
      return lights.length
        ? lights.map((light) => light.device_name || light.name).join(", ")
        : "No lights available";
    }
    if (Array.isArray(marker?.light_selection) && marker.light_selection.length) {
      return marker.light_selection.map((id) => names.get(id) || id).join(", ");
    }
    if (Array.isArray(marker?.lights) && marker.lights.length) {
      return marker.lights.join(", ");
    }
    const lights = this._areaLightOptions();
    return lights.length
      ? lights.map((light) => light.device_name || light.name).join(", ")
      : "No lights available";
  }

  _eventLightPicker(row) {
    const lights = this._areaLightOptions();
    if (!lights.length) {
      return `<p class="help">Assign lights to this area to choose them per event.</p>`;
    }
    const selected = new Set(
      row.lights_mode === "override" ? (row.lights || []) : lights.map((light) => light.entity_id)
    );
    const colors = row.light_colors || {};
    const all = lights.every((light) => selected.has(light.entity_id));
    return `<div class="light-picks" role="group" aria-label="Event Lights">
      <label><input type="checkbox" data-key="lights_all" ${all ? "checked" : ""}>All Lights</label>
      ${lights.map((light) => {
        const label = this._lightLabel(light);
        const text = label.showEntity ? `${label.device} (${label.entity})` : label.device;
        const checked = selected.has(light.entity_id);
        const colorEditor = checked && lightSupportsColor(light)
          ? colorFields({
            color: colors[light.entity_id],
            scope: "event_light",
            entityId: light.entity_id,
            capabilities: light,
          })
          : "";
        return `<div class="light-pick">
          <label><input type="checkbox" data-event-light="${escape(light.entity_id)}"
            ${checked ? "checked" : ""}>${escape(text)}</label>
          ${colorEditor}
        </div>`;
      }).join("")}
    </div>`;
  }

  _facts(row, index) {
    const marker = this._point(index);
    const { defaults } = this._options;
    const pairs = [["Time", marker?.time || clock(row.time) || "Solar Event"]];
    if (defaults) {
      const relative = row.brightness ?? marker?.relative_brightness;
      const brightness = relative != null ? `${relative}% of range` :
        marker?.brightness == null ? "—" : `${marker.brightness}%`;
      pairs.push(["Brightness", brightness]);
      pairs.push(["Brightness Change", row.brightness_change === "fade" ? "Transition" : "Immediate"]);
    } else {
      pairs.push(["Lights", this._lightsLabel(row, marker)]);
      if (this._eventColorApplicable(row, marker)) {
        pairs.push(["Color", colorLabel(this._eventColor(row, marker))]);
      }
    }
    pairs.push(["Trigger Turn-On", this._sensorOn(row, "sensor_on", marker) ? "On" : "Off"]);
    const clearing = this._sensorOn(row, "vacancy_off", marker);
    pairs.push(["Trigger Turn-Off", clearing ? "On" : "Off"]);
    if (clearing) pairs.push(["Inactivity Timeout", `${row.vacancy_minutes ?? this._defaultDelay()} min`]);
    if (this._eventShutoff(row, marker)) pairs.push(["Schedule Turn-Off", "On"]);
    if (this._ignoreSensorAfterManualOff(row, marker)) {
      pairs.push(["Ignore Trigger After Manual Off", "On"]);
    }
    return pairs.map(([key, value]) => `<dt>${escape(key)}</dt><dd>${escape(value)}</dd>`).join("");
  }

  _eventShutoff(row, marker) {
    if (row?.shutoff != null) return Boolean(row.shutoff);
    return Boolean(marker?.shutoff);
  }

  _ignoreSensorAfterManualOff(row, marker) {
    if (typeof row?.ignore_sensor_after_manual_off === "boolean") {
      return row.ignore_sensor_after_manual_off;
    }
    return Boolean(marker?.ignore_sensor_after_manual_off);
  }

  _eventColorApplicable(row, marker) {
    // Color is per light; hide the summary row when no selected light can use it.
    const capable = this._areaLightOptions().filter(lightSupportsColor);
    if (!capable.length) return false;
    if (row?.lights_mode === "override") {
      const selected = new Set(Array.isArray(row.lights) ? row.lights : []);
      if (selected.size) return capable.some((light) => selected.has(light.entity_id));
      if (Array.isArray(marker?.light_selection) && marker.light_selection.length) {
        const preview = new Set(marker.light_selection);
        return capable.some((light) => preview.has(light.entity_id));
      }
      return false;
    }
    return true;
  }

  _eventColor(row, marker) {
    const colors = row?.light_colors || marker?.light_colors;
    if (colors && typeof colors === "object") {
      for (const value of Object.values(colors)) {
        if (value?.color_mode === "color_temp" || value?.color_mode === "hs") return value;
      }
    }
    // Legacy event-level colour still shown for older saved configs.
    if (row?.color_mode === "color_temp" || row?.color_mode === "hs") {
      return {
        color_mode: row.color_mode,
        color_temp_kelvin: row.color_temp_kelvin,
        hs_color: row.hs_color,
      };
    }
    return marker?.color || null;
  }

  _eventForm(row, index) {
    const { anchors, defaults } = this._options;
    const marker = this._point(index);
    const transition = row.brightness_change ?? "set";
    const delay = this._defaultDelay();
    const clearing = this._sensorOn(row, "vacancy_off", marker);
    const shape = {solar: "s_curve", standard: "linear"}[row.curve_shape] ?? row.curve_shape ?? "linear";
    const brightness = row.brightness ?? marker?.relative_brightness ?? marker?.brightness ?? 50;
    const curveFields = defaults ? `<div class="fields">
      ${choice("anchor", "When", anchors, row.anchor)}
      ${row.anchor === CLOCK
        ? inputs("time", "Clock Time", "time", row.time, 'step="1" required') : ""}
      ${row.anchor === CLOCK ? inputs("name", "Event Name", "text", row.name, `placeholder="${escape(clock(row.time))}"`) : ""}
      ${brightnessSlider(brightness)}
      ${choice("brightness_change", "Brightness Change",
        {set:"Immediate",fade:"Transition"}, transition)}
      ${transition === "fade"
        ? choice("curve_shape", "Curve Shape", SHAPES, shape) : ""}
      ${transition === "fade" ? inputs("curve_ratio", "Curve Ratio", "number", row.curve_ratio ?? 1,
        'min="0.000001" step="any"', "1 uses the selected curve as-is. Higher values move more of the change earlier.") : ""}
      </div>` : "";
    const lightsSection = defaults ? "" : `<div class="event-lights">
      <h3>Lights</h3>
      ${this._eventLightPicker(row)}
    </div>`;
    return `<div class="edit">${curveFields}
      ${lightsSection}
      <div class="rules">
      ${toggle("sensor_on", ON_LABEL, this._sensorOn(row, "sensor_on", marker))}
      ${toggle("ignore_sensor_after_manual_off", IGNORE_SENSOR_LABEL, this._ignoreSensorAfterManualOff(row, marker))}
      <span class="help">${IGNORE_SENSOR_HELP}</span>
      ${toggle("vacancy_off", OFF_LABEL, clearing)}
      ${clearing ? unitField({
        key: "vacancy_minutes", label: "Inactivity Timeout", value: row.vacancy_minutes,
        min: 0, max: 240, step: 0.5, unit: "min", fallback: delay,
      }) : ""}
      ${toggle("shutoff", SHUTOFF_LABEL, this._eventShutoff(row, marker))}
      <span class="help">At this event lights turn off. Later trigger or manual activation uses this event’s brightness.</span>
      </div>
      <div class="foot"><button type="button" data-action="edit">Done</button></div>
    </div>`;
  }

  _editableRows() {
    return this._draft.triggers ??= structuredClone(this._preview.events);
  }

  _setLightRange(input, { notify = true } = {}) {
    const entityId = input.dataset.lightRange;
    const bound = input.dataset.bound;
    if (!entityId || !bound) return;
    const host = input.closest("[data-light-range-slider]");
    const minInput = host?.querySelector('[data-bound="min"]');
    const maxInput = host?.querySelector('[data-bound="max"]');
    if (!minInput || !maxInput) return;
    let low = Number(minInput.value);
    let high = Number(maxInput.value);
    if (bound === "min") {
      minInput.style.zIndex = "4";
      maxInput.style.zIndex = "3";
      if (low > high) {
        low = high;
        minInput.value = String(low);
      }
    } else if (bound === "max") {
      maxInput.style.zIndex = "4";
      minInput.style.zIndex = "3";
      if (high < low) {
        high = low;
        maxInput.value = String(high);
      }
    }
    const ranges = this._draft.light_ranges ??= {};
    ranges[entityId] = { min: low, max: high };
    if (host) {
      host.style.setProperty("--range-low", `${((low - 1) / 99) * 100}%`);
      host.style.setProperty("--range-high", `${((high - 1) / 99) * 100}%`);
      const label = host.querySelector("[data-range-label]");
      if (label) label.textContent = `${low}–${high}%`;
      minInput.setAttribute("aria-valuetext", `${low} percent`);
      maxInput.setAttribute("aria-valuetext", `${high} percent`);
    }
    this._lightListSignature = undefined;
    if (notify) this._changed();
  }

  _sliderLabelText(input) {
    const suffix = input.dataset?.valueSuffix ?? "%";
    return `${input.value}${suffix}`;
  }

  _sliderAriaText(input) {
    const suffix = input.dataset?.valueSuffix ?? "%";
    if (suffix === "%") return `${input.value} percent`;
    if (suffix === " K") return `${input.value} kelvin`;
    if (suffix === "°") return `${input.value} degrees`;
    return `${input.value}${suffix}`;
  }

  _input(event) {
    if (event.target?.dataset?.sensorField) {
      this._updateSensorField(event.target);
      return;
    }
    const input = event.target;
    if (input.dataset?.lightRange) {
      this._setLightRange(input, { notify: false });
      return;
    }
    if (input.type !== "range" || !input.dataset?.key) return;
    const host = input.closest(".slider-field");
    const label = host?.querySelector("[data-brightness-label], [data-kelvin-label], [data-hue-label], [data-sat-label]");
    if (label) label.textContent = this._sliderLabelText(input);
    input.setAttribute("aria-valuetext", this._sliderAriaText(input));
    const colorHost = input.closest("[data-color-scope]");
    if (!colorHost) return;
    const key = input.dataset.key;
    if (!["color_temp_kelvin", "hs_hue", "hs_saturation"].includes(key)) return;
    if (key === "color_temp_kelvin") {
      this._updateColorSwatch(colorHost, {
        color_mode: "color_temp",
        color_temp_kelvin: Number(input.value),
      });
      return;
    }
    const hueInput = colorHost.querySelector('[data-key="hs_hue"]');
    const satInput = colorHost.querySelector('[data-key="hs_saturation"]');
    this._updateColorSwatch(colorHost, {
      color_mode: "hs",
      hs_color: [
        Number(hueInput?.value ?? DEFAULT_HS[0]),
        Number(satInput?.value ?? DEFAULT_HS[1]),
      ],
    });
  }

  _colorTarget(input) {
    const fields = input.closest("[data-color-scope]");
    if (!fields) return null;
    return {
      scope: fields.dataset.colorScope,
      entityId: fields.dataset.colorEntity || null,
      article: input.closest("article[data-index]"),
    };
  }

  _lightCapabilities(entityId) {
    return this._areaLightOptions().find((light) => light.entity_id === entityId) || null;
  }

  _applyColorValue(target, key, value) {
    const capabilities = target.entityId ? this._lightCapabilities(target.entityId) : null;
    const write = (bucket) => {
      if (key === "color_mode") {
        if (value === "unset" || value == null || value === "") {
          delete bucket.color_mode;
          delete bucket.color_temp_kelvin;
          delete bucket.hs_color;
          return null;
        }
        if (value === "color_temp" && capabilities && !capabilities.supports_color_temp) {
          return bucket.color_mode ? bucket : null;
        }
        if (value === "hs" && capabilities && !capabilities.supports_hs) {
          return bucket.color_mode ? bucket : null;
        }
        bucket.color_mode = value;
        if (value === "color_temp") {
          bucket.color_temp_kelvin = clampKelvin(
            bucket.color_temp_kelvin ?? DEFAULT_KELVIN, capabilities,
          );
          delete bucket.hs_color;
        } else if (value === "hs") {
          bucket.hs_color = bucket.hs_color || [...DEFAULT_HS];
          delete bucket.color_temp_kelvin;
        }
        return bucket;
      }
      if (!bucket.color_mode || bucket.color_mode === "unset") {
        bucket.color_mode = key === "color_temp_kelvin" ? "color_temp" : "hs";
      }
      if (key === "color_temp_kelvin") {
        if (capabilities && !capabilities.supports_color_temp) return bucket.color_mode ? bucket : null;
        bucket.color_mode = "color_temp";
        bucket.color_temp_kelvin = clampKelvin(value, capabilities);
        delete bucket.hs_color;
      } else if (key === "hs_hue" || key === "hs_saturation") {
        if (capabilities && !capabilities.supports_hs) return bucket.color_mode ? bucket : null;
        bucket.color_mode = "hs";
        const current = bucket.hs_color || [...DEFAULT_HS];
        bucket.hs_color = [
          key === "hs_hue" ? value : current[0],
          key === "hs_saturation" ? value : current[1],
        ];
        delete bucket.color_temp_kelvin;
      }
      return bucket;
    };

    if (target.scope === "light" && target.entityId) {
      const colors = this._draft.light_colors ??= {};
      const next = write({ ...(colors[target.entityId] || {}) });
      if (!next) delete colors[target.entityId];
      else colors[target.entityId] = next;
      this._lightListSignature = undefined;
      return;
    }
    if (!target.article || target.scope !== "event_light" || !target.entityId) return;
    const index = Number(target.article.dataset.index);
    const row = this._editableRows()[index];
    const colors = row.light_colors ??= {};
    const next = write({ ...(colors[target.entityId] || {}) });
    if (!next) delete colors[target.entityId];
    else colors[target.entityId] = next;
    if (!Object.keys(colors).length) delete row.light_colors;
    return row;
  }

  _updateColorSwatch(host, color) {
    const swatch = host?.querySelector?.("[data-color-swatch]");
    if (!swatch) return;
    const fill = colorCss(color);
    swatch.style.background = fill || "transparent";
  }

  _updateSensorField(input) {
    const index = Number(input.dataset.sensorIndex);
    const row = this._draft.sensors?.[index];
    if (!row) return;
    const field = input.dataset.sensorField;
    if (field === "active_state") row.active_state = input.value;
    else if (field === "on_seconds") row.on_seconds = input.value === "" ? 0 : Number(input.value);
    else if (field === "off_seconds") row.off_seconds = input.value === "" ? 0 : Number(input.value);
    this._changed();
  }

  _change(event) {
    if (event.target?.dataset?.sensorField) {
      this._updateSensorField(event.target);
      return;
    }
    const input = event.target;
    if (input.dataset?.lightRange) {
      this._setLightRange(input);
      return;
    }
    if (input.dataset?.eventLight || input.dataset?.key === "lights_all") {
      const article = input.closest("article[data-index]");
      if (!article) return;
      this._customizedEvents = true;
      const row = this._editableRows()[Number(article.dataset.index)];
      this._updateEventLights(row, article, input);
      this._open.add(Number(article.dataset.index));
      this._renderEvents();
      this._changed();
      return;
    }
    const colorTarget = this._colorTarget(input);
    const key = input.dataset?.key;
    if (!key) return;
    const value = input.type === "checkbox" ? input.checked :
      input.type === "number" || input.type === "range"
        ? (input.value === "" ? null : Number(input.value))
        : input.value;
    if (colorTarget && ["color_mode", "color_temp_kelvin", "hs_hue", "hs_saturation"].includes(key)) {
      const row = this._applyColorValue(colorTarget, key, value);
      if (colorTarget.scope === "light") {
        this._renderLightList();
      } else if (colorTarget.article) {
        const index = Number(colorTarget.article.dataset.index);
        this._syncEditingPreset();
        if (key === "color_mode") {
          this._open.add(index);
          this._renderEvents();
        } else {
          colorTarget.article.querySelector(".facts").innerHTML = this._facts(row, index);
          const label = input.closest(".slider-field")?.querySelector(
            "[data-kelvin-label], [data-hue-label], [data-sat-label]",
          );
          if (label) label.textContent = this._sliderLabelText(input);
        }
      }
      this._changed();
      return;
    }
    const article = input.closest("article[data-index]");
    if (!article) {
      if (key === "editing_preset_id") {
        this._selectPreset(value);
        this._changed();
        return;
      }
      if (key === "preset_name") {
        const editing = this._draft.presets?.find((preset) => preset.id === this._draft.editing_preset_id);
        if (editing) editing.name = value;
        this._renderPresetFields();
        this._changed();
        return;
      }
      this._draft[key] = value;
      if (key === "preset_id") {
        this._presetChanged = true;
        this._open.clear();
      }
    } else {
      const index = Number(article.dataset.index);
      const row = this._editableRows()[index];
      this._updateEvent(row, key, value);
      this._syncEditingPreset();
      if (["anchor","brightness_change","sensor_on","vacancy_off","shutoff","ignore_sensor_after_manual_off"].includes(key)) {
        this._renderEvents();
      } else {
        article.querySelector("h3").textContent = labelFor(row, this._options.anchors);
        article.querySelector(".facts").innerHTML = this._facts(row, index);
        const name = article.querySelector('[data-key="name"]');
        if (name && key === "time") name.placeholder = clock(row.time) || "";
        if (key === "brightness") {
          const label = article.querySelector("[data-brightness-label]");
          if (label) label.textContent = `${value}%`;
        }
      }
    }
    this._changed();
  }

  _pruneEventLightColors(row, selected) {
    if (!row.light_colors) return;
    row.light_colors = Object.fromEntries(
      Object.entries(row.light_colors).filter(([entityId]) => selected.includes(entityId)),
    );
    if (!Object.keys(row.light_colors).length) delete row.light_colors;
  }

  _updateEventLights(row, article, input) {
    const lights = this._areaLightOptions();
    const allBox = article.querySelector('[data-key="lights_all"]');
    if (input?.dataset?.key === "lights_all") {
      if (allBox?.checked) {
        row.lights_mode = "default";
        delete row.lights;
        this._pruneEventLightColors(row, lights.map((light) => light.entity_id));
        for (const box of article.querySelectorAll("[data-event-light]")) box.checked = true;
        return;
      }
      const selected = [...article.querySelectorAll("[data-event-light]:checked")]
        .map((box) => box.dataset.eventLight);
      row.lights_mode = "override";
      row.lights = selected.length ? selected : lights.map((light) => light.entity_id);
      this._pruneEventLightColors(row, row.lights);
      return;
    }
    if (allBox) allBox.checked = false;
    let selected = [...article.querySelectorAll("[data-event-light]:checked")]
      .map((box) => box.dataset.eventLight);
    if (!selected.length && input?.dataset?.eventLight) {
      input.checked = true;
      selected = [input.dataset.eventLight];
    }
    if (selected.length === lights.length) {
      row.lights_mode = "default";
      delete row.lights;
      this._pruneEventLightColors(row, selected);
      if (allBox) allBox.checked = true;
      return;
    }
    row.lights_mode = "override";
    row.lights = selected;
    this._pruneEventLightColors(row, selected);
  }

  _updateEvent(row, key, value) {
    if (key === "anchor") {
      if (value !== CLOCK) delete row.time;
      else row.time ||= "12:00:00";
      if (value !== CLOCK) delete row.name;
    }
    if (key === "time") {
      row.time = normalizeClockTime(value) || value;
      return;
    }
    if (key === "brightness") {
      delete row.brightness_level;
      row.brightness = value;
      return;
    }
    if (key === "shutoff" || key === "ignore_sensor_after_manual_off") {
      row[key] = Boolean(value);
      return;
    }
    const policy = key in SENSOR_FIELDS;
    if (value == null && key !== "vacancy_minutes") delete row[key];
    else row[key] = policy ? (value ? "allow" : "block") : value;
  }

  _syncRoomEventPolicies() {
    if (this._options?.defaults || !Array.isArray(this._draft?.triggers)) return;
    this._draft.event_policies = this._draft.triggers.map((row) => {
      const policy = { anchor: row.anchor };
      if (row.anchor === CLOCK) {
        if (row.time != null) policy.time = normalizeClockTime(row.time) || row.time;
        if (row.name) policy.name = row.name;
      }
      for (const key of [
        "lights_mode", "lights", "sensor_on", "vacancy_off", "vacancy_minutes",
        "shutoff", "ignore_sensor_after_manual_off", "light_colors",
      ]) {
        if (key in row) policy[key] = structuredClone(row[key]);
      }
      return policy;
    });
  }

  _action(event) {
    const button = event.target.closest?.("button[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "add-sensor") {
      (this._draft.sensors ??= this._sensorRows()).push({
        entity_id: "",
        active_state: "on",
        on_seconds: 0,
        off_seconds: 0,
      });
      this._renderSensors();
      this._changed();
      return;
    }
    if (action === "remove-sensor") {
      const index = Number(button.dataset.sensorIndex);
      this._draft.sensors = this._sensorRows().filter((_, rowIndex) => rowIndex !== index);
      this._draft.sensor = this._draft.sensors[0]?.entity_id || null;
      this._renderSensors();
      this._changed();
      return;
    }
    if (action === "add-preset") {
      this._syncEditingPreset();
      const id = newPresetId();
      const preset = {
        id,
        name: `Preset ${(this._draft.presets?.length || 0) + 1}`,
        triggers: structuredClone(this._draft.triggers || this._preview.events || []),
      };
      (this._draft.presets ??= []).push(preset);
      this._draft.editing_preset_id = id;
      this._draft.triggers = structuredClone(preset.triggers);
      this._open.clear();
      this._renderPresetFields();
      this._renderEvents();
      this._changed();
      return;
    }
    if (action === "delete-preset") {
      if ((this._draft.presets?.length || 0) <= 1) return;
      this._draft.presets = this._draft.presets.filter(
        (preset) => preset.id !== this._draft.editing_preset_id
      );
      this._selectPreset(this._draft.presets[0].id);
      this._changed();
      return;
    }
    const article = button.closest("article[data-index]");
    const index = Number(article?.dataset.index);
    if (action === "edit") {
      // Closing collapses a tall form; the dialog scroll stays put, so the event
      // can end up above the viewport. Re-align after render (global + room).
      if (this._open.has(index)) this._open.delete(index);
      else this._open.add(index);
      this._renderEvents();
      this._scrollEventIntoView(index);
      return;
    }
    if (!this._options.defaults) return;
    const rows = this._editableRows();
    if (action === "add") {
      rows.push({
        anchor: CLOCK, time: "12:00:00", brightness: 50, brightness_change: "set",
        lights_mode: "default", sensor_on: "block", vacancy_off: "block", vacancy_minutes: null,
        ignore_sensor_after_manual_off: false,
      });
      this._open.add(rows.length - 1);
    } else if (action === "delete") {
      this._open.clear();
      rows.splice(index, 1);
    }
    this._syncEditingPreset();
    this._renderEvents();
    this._changed();
    if (action === "add") this._scrollEventIntoView(rows.length - 1);
  }

  _scrollEventIntoView(index) {
    requestAnimationFrame(() => {
      this._events
        ?.querySelector(`article[data-index="${index}"]`)
        ?.scrollIntoView({ block: "nearest", inline: "nearest" });
    });
  }

  _changed() {
    this._syncRoomEventPolicies();
    this.dispatchEvent(new CustomEvent("value-changed", {
      detail: {value: structuredClone(this._draft)}, bubbles: true, composed: true,
    }));
    clearTimeout(this._timer);
    const sequence = ++this._sequence;
    this._timer = setTimeout(async () => {
      try {
        const preview = await this._hass.callWS({
          type: "responsive_lighting/settings_preview",
          defaults: this._options.defaults,
          ...(this._options.entryId ? {entry_id: this._options.entryId} : {}),
          draft: this._draft,
        });
        if (sequence !== this._sequence || !this.isConnected) return;
        this._preview = preview;
        this._error.hidden = true;
        this._plot();
        this._renderLightList();
        this._renderPresetSelect();
        if (this._options.defaults) {
          if (preview.presets) {
            // Keep local names/ids; refresh only when server sorted events for the active preset.
            if (!this._open.size && Array.isArray(this._draft.triggers) && Array.isArray(preview.events)
                && this._draft.triggers.length === preview.events.length) {
              this._draft.triggers = structuredClone(preview.events);
              this._syncEditingPreset();
              this._renderEvents();
              return;
            }
          }
        } else if (this._presetChanged) {
          this._presetChanged = false;
          this._draft.triggers = structuredClone(preview.events || []);
          this._renderEvents();
          return;
        }
        if (!this._events) return;
        for (const article of this._events.querySelectorAll("article")) {
          const index = Number(article.dataset.index);
          const row = this._rows()[index];
          if (!row) continue;
          article.querySelector(".facts").innerHTML = this._facts(row, index);
          const delay = article.querySelector('input[data-key="vacancy_minutes"]');
          if (delay) delay.placeholder = this._defaultDelay();
        }
      } catch (error) {
        if (sequence !== this._sequence || !this.isConnected) return;
        this._error.textContent = error.message;
        this._error.hidden = false;
      }
    }, 180);
  }

  _solarEstimateNotice(schedule) {
    const notice = this._root?.querySelector(".solar-estimate");
    if (!notice) return;
    if (!schedule?.estimated_solar_times) {
      notice.hidden = true;
      notice.innerHTML = "";
      return;
    }
    const times = schedule.solar_times || {};
    const missing = new Set(times.missing || []);
    const rows = [
      ["dawn", "Dawn", times.dawn],
      ["sunrise", "Sunrise", times.sunrise],
      ["noon", "Solar Noon", times.noon],
      ["sunset", "Sunset", times.sunset],
    ].filter(([, , value]) => value);
    notice.innerHTML = `<strong>Estimated solar times</strong>
      <p>Some sun events could not be calculated for this location today. Approximate clock times are used for the solar day; schedule events anchored to missing sun events are skipped.</p>
      <ul>${rows.map(([key, label, value]) =>
        `<li>${escape(label)}: ${escape(value)}${missing.has(key) ? " (fallback)" : ""}</li>`).join("")}</ul>`;
    notice.hidden = false;
  }

  _plot() {
    const schedule = this._preview.schedule;
    this._solarEstimateNotice(schedule);
    const graph = this._graph;
    if (!customElements.get("responsive-lighting-chart")) {
      customElements.whenDefined("responsive-lighting-chart").then(() => { graph.schedule = this._preview.schedule; });
    } else graph.schedule = schedule;
  }
}

export function createRoomSettings(revision) {
  const tag = `responsive-lighting-room-settings-${revision}`;
  if (!customElements.get(tag)) customElements.define(tag, ResponsiveLightingSettings);
  return document.createElement(tag);
}
