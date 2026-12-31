"""Setup on screen: the robot first, then alarm and alerts, each on its own page later under Configure."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector as sel

from . import async_serve_pictures
from .const import (
    ALARM_BUILT_IN,
    ALARM_EXISTING,
    ALARM_NONE,
    CONF_AI,
    CONF_ALARM_MODE,
    CONF_AUTO_ARM,
    CONF_CODE,
    CONF_DOORS,
    CONF_ENTRY_S,
    CONF_EXIT_S,
    CONF_HAZARDS,
    CONF_KEEP_DAYS,
    CONF_MOTION,
    CONF_OUTPUTS,
    CONF_PANEL,
    CONF_PEOPLE,
    CONF_PERSON_SENSORS,
    CONF_PET_SENSORS,
    CONF_PET_SPOTS,
    CONF_PHONES,
    CONF_ROBOT,
    CONF_ROOMS,
    CONF_SIREN,
    CONF_SPOTS,
    DEFAULTS,
    DOMAIN,
    MATIC,
)

NAMES = sel.TextSelector(sel.TextSelectorConfig(multiple=True))


def _entities(domain: str | list[str], *, many: bool = True, **more: Any) -> sel.EntitySelector:
    return sel.EntitySelector(sel.EntitySelectorConfig(domain=domain, multiple=many, **more))


def _number(low: int, high: int, unit: str) -> vol.All:
    return vol.All(sel.NumberSelector(sel.NumberSelectorConfig(min=low, max=high, unit_of_measurement=unit, mode=sel.NumberSelectorMode.BOX)), vol.Coerce(int))


def _phones(hass: HomeAssistant) -> sel.SelectSelector:
    names = sorted(n for n in hass.services.async_services_for_domain("notify") if n.startswith("mobile_app_"))
    return sel.SelectSelector(sel.SelectSelectorConfig(options=names, multiple=True, custom_value=True))


def _found(hass: HomeAssistant) -> dict[str, Any]:
    """What a new user need not type: the only robot, and the rooms it knows."""
    robots = [e.entity_id for e in er.async_get(hass).entities.values() if e.platform == MATIC and e.domain == "vacuum" and not e.disabled]
    return {CONF_ROOMS: _rooms(hass, robots)} | ({CONF_ROBOT: robots[0]} if len(robots) == 1 else {})


def _rooms(hass: HomeAssistant, robots: list[str]) -> list[str]:
    known = [state.attributes.get("rooms") for robot in robots if (state := hass.states.get(robot))]
    return list(dict.fromkeys(str(name) for rooms in known if isinstance(rooms, dict) for name in rooms.values()))


def _robot(hass: HomeAssistant) -> dict:
    return {
        vol.Required(CONF_ROBOT): _entities("vacuum", many=False, integration=MATIC),
        vol.Optional(CONF_ROOMS): sel.SelectSelector(sel.SelectSelectorConfig(options=_found(hass)[CONF_ROOMS], multiple=True, custom_value=True)),
        vol.Optional(CONF_SPOTS): NAMES,
        vol.Optional(CONF_HAZARDS): _entities("binary_sensor"),
    }


def _alarm_mode(_hass: HomeAssistant) -> dict:
    modes = [ALARM_NONE, ALARM_BUILT_IN, ALARM_EXISTING]
    return {vol.Required(CONF_ALARM_MODE): sel.SelectSelector(sel.SelectSelectorConfig(options=modes, translation_key=CONF_ALARM_MODE, mode=sel.SelectSelectorMode.LIST))}


def _panel(_hass: HomeAssistant) -> dict:
    return {vol.Required(CONF_PANEL): _entities("alarm_control_panel", many=False)}


def _built_in(_hass: HomeAssistant) -> dict:
    return {
        vol.Optional(CONF_DOORS): _entities("binary_sensor"),
        vol.Optional(CONF_MOTION): _entities("binary_sensor"),
        vol.Optional(CONF_PEOPLE): _entities("person"),
        vol.Optional(CONF_AUTO_ARM): sel.BooleanSelector(),
        vol.Optional(CONF_EXIT_S): _number(0, 300, "s"),
        vol.Optional(CONF_ENTRY_S): _number(0, 300, "s"),
        vol.Optional(CONF_OUTPUTS): _entities(["siren", "switch", "light"]),
        vol.Optional(CONF_CODE): sel.TextSelector(sel.TextSelectorConfig(type=sel.TextSelectorType.PASSWORD)),
    }


def _alarm(hass: HomeAssistant) -> dict:
    return {**_alarm_mode(hass), vol.Optional(CONF_PANEL): _entities("alarm_control_panel", many=False), **_built_in(hass)}


def _alerts(hass: HomeAssistant) -> dict:
    return {
        vol.Optional(CONF_PHONES): _phones(hass),
        vol.Optional(CONF_AI): _entities("ai_task", many=False),
        vol.Optional(CONF_PERSON_SENSORS): _entities("binary_sensor"),
        vol.Optional(CONF_SIREN): sel.BooleanSelector(),
        vol.Optional(CONF_KEEP_DAYS): _number(1, 90, "d"),
    }


def _pet(_hass: HomeAssistant) -> dict:
    return {
        vol.Optional(CONF_AI): _entities("ai_task", many=False),
        vol.Optional(CONF_PET_SPOTS): NAMES,
        vol.Optional(CONF_PET_SENSORS): _entities("binary_sensor"),
    }


PAGES = {"robot": _robot, "alarm": _alarm, "alerts": _alerts, "pet": _pet}


def problem(data: dict[str, Any]) -> dict[str, str]:
    if CONF_ROBOT in data and not (data.get(CONF_SPOTS) or data.get(CONF_ROOMS)):
        return {"base": "no_stops"}
    if data.get(CONF_ALARM_MODE) == ALARM_EXISTING and not data.get(CONF_PANEL):
        return {CONF_PANEL: "no_panel"}
    if data.get(CONF_ALARM_MODE) == ALARM_BUILT_IN and data.get(CONF_AUTO_ARM) and not data.get(CONF_PEOPLE):
        return {CONF_PEOPLE: "no_people"}
    return {}


class AutoMaticFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AutoMaticOptions()

    async def _picture(self, name: str) -> dict[str, str]:
        return {"picture": f"{await async_serve_pictures(self.hass)}/{name}.svg"}

    async def _page(self, fields: dict, step: str, given: dict[str, Any] | None, *, check: bool = True) -> ConfigFlowResult | None:
        errors = problem({**self._data, **given}) if given is not None and check else {}
        if given is not None and not errors:
            self._data |= given
            return None
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), {**DEFAULTS, **_found(self.hass), **self._data, **(given or {})})
        picture = await self._picture({"user": "robot", "alerts": "alerts"}.get(step, "alarm"))
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors, description_placeholders=picture)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self.hass.services.has_service(MATIC, "run_photo_tour"):
            return self.async_abort(reason="no_matic")
        return await self._page(_robot(self.hass), "user", user_input) or await self.async_step_alarm()

    async def async_step_alarm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One question. Only who wants an alarm sees the rest."""
        if page := await self._page(_alarm_mode(self.hass), "alarm", user_input, check=False):
            return page
        return await {ALARM_BUILT_IN: self.async_step_built_in, ALARM_EXISTING: self.async_step_panel}.get(self._data[CONF_ALARM_MODE], self.async_step_alerts)()

    async def async_step_built_in(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._page(_built_in(self.hass), "built_in", user_input) or await self.async_step_alerts()

    async def async_step_panel(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._page(_panel(self.hass), "panel", user_input) or await self.async_step_alerts()

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fields = {k: v for k, v in _alerts(self.hass).items() if k != CONF_SIREN or self._data[CONF_ALARM_MODE] != ALARM_NONE}
        return await self._page(fields, "alerts", user_input) or self.async_create_entry(title="AutoMatic", data=self._data, description="next", description_placeholders=await self._picture("ready"))


class AutoMaticOptions(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=list(PAGES))

    async def _page(self, name: str, given: dict[str, Any] | None) -> ConfigFlowResult:
        now = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}
        fields = PAGES[name](self.hass)
        errors = problem(given) if given is not None else {}
        if given is not None and not errors:
            # A field that was emptied is missing from the answer: store that it is empty, or the old value from setup comes back.
            emptied = {str(f): DEFAULTS.get(str(f), "") if not isinstance(DEFAULTS.get(str(f)), list) else [] for f in fields if str(f) not in given}
            return self.async_create_entry(data={**self.config_entry.options, **emptied, **given})
        return self.async_show_form(step_id=name, data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), {k: v for k, v in (given or now).items() if v != ""}), errors=errors)

    async def async_step_robot(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._page("robot", user_input)

    async def async_step_alarm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._page("alarm", user_input)

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._page("alerts", user_input)

    async def async_step_pet(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._page("pet", user_input)
