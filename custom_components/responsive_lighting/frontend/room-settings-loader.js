const selectorType = "responsive-lighting-room-editor";
const hashedEditor = /^\/responsive_lighting\/frontend\/([a-f0-9]{12})\/room-settings\.js(?:\?.*)?$/;
const stableEditor = /^\/responsive_lighting\/frontend\/room-settings\.js(?:\?(?:.*&)?v=([a-f0-9]{12})(?:&.*)?)?$/;
const reloadFlag = "responsive_lighting_editor_reload";

function editorRevision(url) {
  if (!url) return undefined;
  return hashedEditor.exec(url)?.[1] || stableEditor.exec(url)?.[1];
}

async function recoverFrontendCache() {
  if (window.sessionStorage?.getItem(reloadFlag)) return false;
  try {
    window.sessionStorage?.setItem(reloadFlag, "1");
  } catch {
    return false;
  }
  try {
    if ("caches" in window) {
      const keys = await window.caches.keys();
      await Promise.all(keys.map((key) => window.caches.delete(key)));
    }
  } catch {
    // Companion WebViews may deny Cache Storage; still force a document reload.
  }
  const next = new URL(window.location.href);
  next.searchParams.set("rl_editor", Date.now().toString(36));
  window.location.assign(next.toString());
  return true;
}

function clearReloadFlag() {
  try {
    window.sessionStorage?.removeItem(reloadFlag);
  } catch {
    // Ignore quota / private-mode failures.
  }
}

class ResponsiveLightingRoomEditor extends HTMLElement {
  set selector(selector) {
    const options = selector[selectorType];
    if (this._options && this._options.editorUrl === options.editorUrl) return;
    this._options = options;
    this._loadEditor(options);
  }

  set value(value) {
    this._value = value;
    if (this._editor) this._editor.value = value;
  }

  get value() {
    return this._editor?.value ?? this._value;
  }

  set hass(hass) {
    this._hass = hass;
    if (this._editor) this._editor.hass = hass;
  }

  reportValidity() {
    return Boolean(this._editor);
  }

  async _loadEditor(options) {
    const url = options.editorUrl;
    const revision = editorRevision(url);
    this._value = this.value;
    this._editor = undefined;
    this.replaceChildren();
    try {
      if (!revision) throw new Error("Room Settings asset missing");
      const { createRoomSettings } = await import(url);
      if (this._options !== options) return;
      const editor = createRoomSettings(revision);
      // Home Assistant forms listen on the selector element itself. Re-fire
      // editor updates from this host so checkbox/light edits are submitted.
      // Attach before options/value/hass so the initial hydrated draft is kept.
      editor.addEventListener("value-changed", (event) => {
        event.stopPropagation();
        this._value = event.detail?.value;
        this.dispatchEvent(new CustomEvent("value-changed", {
          detail: { value: this._value },
          bubbles: true,
          composed: true,
        }));
      });
      editor.options = options;
      editor.value = this._value;
      editor.hass = this._hass;
      this._editor = editor;
      this.replaceChildren(editor);
      clearReloadFlag();
    } catch {
      if (this._options !== options) return;
      if (await recoverFrontendCache()) return;
      const error = document.createElement("p");
      error.role = "alert";
      error.textContent = "Room Settings could not load. Reload Home Assistant and try again.";
      this.replaceChildren(error);
    }
  }
}

function sortIntegrationEntries(registry) {
  const pageTag = "ha-config-integration-page";
  const orderInstalled = Symbol.for("responsive-lighting.entry-order");
  registry.whenDefined(pageTag).then(() => {
    const prototype = registry.get(pageTag).prototype;
    if (prototype[orderInstalled] || typeof prototype.render !== "function") return;
    const render = prototype.render;
    prototype[orderInstalled] = true;
    prototype.render = function (...args) {
      // Home Assistant has no per-integration sort option. Scope the ordering to this page.
      const normalEntries = this._normalEntries;
      if (this.domain !== "responsive_lighting" || typeof normalEntries !== "function") {
        return render.apply(this, args);
      }
      this._normalEntries = (entries, language) => {
        const ordered = normalEntries.call(this, entries, language);
        const collator = new Intl.Collator(language, { numeric: true, sensitivity: "base" });
        const isGlobal = (entry) =>
          entry.unique_id === "responsive_lighting_global_defaults" ||
          entry.title === "Global Settings" ||
          entry.title === "Global Defaults";
        return [...ordered].sort((a, b) =>
          Number(isGlobal(b)) - Number(isGlobal(a)) || collator.compare(a.title, b.title));
      };
      try {
        return render.apply(this, args);
      } finally {
        this._normalEntries = normalEntries;
      }
    };
  });
}

function register() {
  const registry = window.customElements;
  if (document.querySelector("home-assistant") &&
      !window.__haScopedRegistryReady && !registry.get("home-assistant")) {
    window.setTimeout(register, 50);
    return;
  }
  const tag = `ha-selector-${selectorType}`;
  if (!registry.get(tag)) {
    registry.define(tag, ResponsiveLightingRoomEditor);
    sortIntegrationEntries(registry);
  }
}

register();
