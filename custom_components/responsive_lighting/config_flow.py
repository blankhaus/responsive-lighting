"""Configure a room and edit its lighting schedule."""

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    NumberSelector,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorMode,
)

from .const import CONFIG_MINOR_VERSION, DEFAULTS, DOMAIN, MANUAL
from .editor import (
    FIELDS,
    GLOBAL_ID,
    RoomSettingsSelector,
    apply_draft,
    available_room_areas,
    editor_descriptor,
    global_config,
    global_draft,
    preview,
    room_draft,
)
from .presets import DEFAULT_PRESET_ID, builtin_presets, normalize_presets


def _number(
    low: float, high: float, unit: str | None = None, step: float = 1
) -> NumberSelector:
    return NumberSelector(
        {
            "min": low,
            "max": high,
            "step": step,
            "mode": NumberSelectorMode.BOX,
            **({"unit_of_measurement": unit} if unit else {}),
        }
    )


class _RoomForm:
    """Share the event editor between setup and options."""

    _values: dict

    async def _edit_settings(
        self,
        step_id: str,
        user_input: dict | None,
        *,
        defaults: bool = False,
        new: bool = False,
    ) -> ConfigFlowResult:
        source = self._values
        errors = {}
        draft = room_draft(source) if not defaults else global_draft(source)
        descriptor_source = source
        if user_input is not None:
            draft = user_input["settings"]
            try:
                if new and not defaults:
                    area_id = draft.get("area")
                    if not isinstance(area_id, str) or not (
                        room_title := available_room_areas(self.hass).get(area_id)
                    ):
                        raise vol.Invalid(
                            "Choose an unconfigured room with at least one enabled light."
                        )
                values = apply_draft(
                    source, draft, global_defaults=defaults, hass=self.hass
                )
                preview_values = values
                if defaults:
                    preview_values = {
                        **values,
                        "editing_preset_id": draft.get("editing_preset_id"),
                        "triggers": draft.get("triggers"),
                    }
                result = preview(
                    self.hass,
                    values if defaults else global_config(self.hass),
                    preview_values,
                    defaults=defaults,
                )
                if defaults and result.get("events") and values.get("presets"):
                    editing_id = draft.get("editing_preset_id")
                    values["presets"] = [
                        (
                            {**preset, "triggers": result["events"]}
                            if preset["id"] == editing_id
                            else preset
                        )
                        for preset in values["presets"]
                    ]
            except (vol.Invalid, KeyError, TypeError, ValueError) as err:
                errors["base"] = "editor_error"
                message = str(err)
                # Keep the submitted draft in the editor after a rejected save so
                # newly added events are not replaced by the last saved preview.
                descriptor_source = {**source, **draft}
                if draft.get("presets") is not None:
                    descriptor_source["presets"] = draft["presets"]
                if draft.get("triggers") is not None:
                    descriptor_source["triggers"] = draft["triggers"]
            else:
                if new:
                    if defaults:
                        title = "Global Settings"
                        unique_id = GLOBAL_ID
                    else:
                        title = room_title
                        unique_id = values["area"] = area_id
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=title, data=values)
                return self.async_create_entry(title="", data=values)
        try:
            descriptor = editor_descriptor(
                self.hass,
                descriptor_source,
                defaults=defaults,
                new=new,
                entry_id=None if new else self.config_entry.entry_id,
            )
        except (vol.Invalid, KeyError, TypeError, ValueError):
            # Fall back to the last saved config when the draft cannot be previewed
            # (for example an inverted solar range), but still show draft events
            # and any unsaved Global Settings presets.
            descriptor = editor_descriptor(
                self.hass,
                source,
                defaults=defaults,
                new=new,
                entry_id=None if new else self.config_entry.entry_id,
            )
            fallback_preview = dict(descriptor["preview"])
            if draft.get("triggers") is not None:
                fallback_preview["events"] = draft["triggers"]
            if defaults and draft.get("presets") is not None:
                preview_presets = [
                    {"id": preset["id"], "name": preset["name"]}
                    for preset in normalize_presets(
                        draft["presets"], fallback_config=draft
                    )
                ]
                fallback_preview["presets"] = preview_presets
                if draft.get("editing_preset_id") is not None:
                    fallback_preview["editing_preset_id"] = draft[
                        "editing_preset_id"
                    ]
                descriptor = {
                    **descriptor,
                    "presets": preview_presets,
                    "preview": fallback_preview,
                }
            elif draft.get("triggers") is not None:
                descriptor = {**descriptor, "preview": fallback_preview}
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required("settings", default=draft): RoomSettingsSelector(
                        descriptor
                    ),
                }
            ),
            description_placeholders={"message": message} if errors else None,
            errors=errors,
            last_step=True,
        )


class ResponsiveLightingConfigFlow(_RoomForm, ConfigFlow, domain=DOMAIN):
    """Set up a room through Home Assistant."""

    VERSION = 1
    MINOR_VERSION = CONFIG_MINOR_VERSION

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        """Choose between adding a room and editing integration-wide defaults."""
        self._native_setup = (
            "frontend" in self.hass.config.components
            and DOMAIN not in self.hass.config.components
        )
        if global_config(self.hass):
            return await self.async_step_add_room()
        return self.async_show_menu(
            step_id="user",
            menu_options={"add_room": "Add Room", "global_settings": "Global Settings"},
        )

    async def async_step_add_room(self, user_input=None) -> ConfigFlowResult:
        """Set up and save the room in one form."""
        if user_input is None and not available_room_areas(self.hass):
            return self.async_abort(reason="no_available_rooms")
        if not hasattr(self, "_values"):
            self._values = {
                "lights": [],
                "light_ranges": {},
                "preset_id": DEFAULT_PRESET_ID,
                "turn_on": MANUAL,
                "turn_off": MANUAL,
            }
        if getattr(self, "_native_setup", False):
            return await self.async_step_initial_room(user_input)
        return await self._edit_settings("add_room", user_input, new=True)

    async def async_step_initial_room(self, user_input=None) -> ConfigFlowResult:
        """Allow first-time setup before the browser has the custom editor asset."""
        areas = available_room_areas(self.hass)
        if not areas:
            return self.async_abort(reason="no_available_rooms")
        errors = {}
        if user_input is not None:
            if user_input["area"] not in areas:
                errors["area"] = "select_area"
            if not errors:
                return await self._edit_settings(
                    "add_room",
                    {
                        "settings": user_input
                        | {
                            "preset_id": DEFAULT_PRESET_ID,
                            "light_ranges": {},
                        }
                    },
                    new=True,
                )
        binary = EntitySelector({"filter": [{"domain": "binary_sensor"}]})
        return self.async_show_form(
            step_id="initial_room",
            data_schema=vol.Schema(
                {
                    vol.Required("area"): SelectSelector(
                        {
                            "mode": SelectSelectorMode.DROPDOWN,
                            "options": [
                                {"value": area_id, "label": name}
                                for area_id, name in areas.items()
                            ],
                        }
                    ),
                    vol.Optional("sensor"): binary,
                }
            ),
            errors=errors or None,
            last_step=True,
        )

    async def async_step_global_settings(self, user_input=None) -> ConfigFlowResult:
        """Create the global defaults entry."""
        if not hasattr(self, "_values"):
            self._values = {
                **{key: DEFAULTS[key] for key in FIELDS},
                "presets": builtin_presets(DEFAULTS),
            }
        if getattr(self, "_native_setup", False):
            return await self.async_step_initial_defaults(user_input)
        return await self._edit_settings(
            "global_settings", user_input, defaults=True, new=True
        )

    async def async_step_initial_defaults(self, user_input=None) -> ConfigFlowResult:
        """Create Global Settings before the browser has the editor asset."""
        if user_input is not None:
            return await self._edit_settings(
                "global_settings", {"settings": user_input}, defaults=True, new=True
            )
        values = DEFAULTS
        fields = {
            vol.Optional(key, default=values[key]): _number(low, high, unit, step)
            for key, (_, low, high, step, unit) in FIELDS.items()
        }
        return self.async_show_form(
            step_id="initial_defaults",
            data_schema=vol.Schema(fields),
            last_step=True,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> "ResponsiveLightingOptionsFlow":
        """Return the options flow for this entry."""
        return ResponsiveLightingOptionsFlow()


class ResponsiveLightingOptionsFlow(_RoomForm, OptionsFlowWithReload):
    """Edit a room and reload its controller when the user saves."""

    async def async_step_init(
        self, _user_input: dict | None = None
    ) -> ConfigFlowResult:
        """Choose the room settings to edit."""
        self._values = dict(self.config_entry.data) | dict(self.config_entry.options)
        if self.config_entry.unique_id == GLOBAL_ID:
            self.automatic_reload = False
            return await self.async_step_global_settings()
        return await self.async_step_settings()

    async def async_step_settings(self, user_input=None) -> ConfigFlowResult:
        """Open the combined room and event editor."""
        return await self._edit_settings("settings", user_input)

    async def async_step_global_settings(self, user_input=None) -> ConfigFlowResult:
        """Open the integration-wide editor."""
        return await self._edit_settings("global_settings", user_input, defaults=True)
