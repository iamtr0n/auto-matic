"""Pairing and the privacy page, as short as they can be. Photo trips are off, as with the real one."""

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.core import callback

ALLOWED = "photo_allow_unattended"


class Pair(ConfigFlow, domain="matic_robot"):
    async def async_step_user(self, given=None):
        return self.async_create_entry(title="Demo robot", data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Privacy()


class Privacy(OptionsFlow):
    async def async_step_init(self, given=None):
        return self.async_show_menu(step_id="init", menu_options=["photo_settings"])

    async def async_step_photo_settings(self, given=None):
        if given is not None:
            return self.async_create_entry(data=given)
        return self.async_show_form(step_id="photo_settings", data_schema=vol.Schema({vol.Required(ALLOWED, default=self.config_entry.options.get(ALLOWED, False)): bool}))
