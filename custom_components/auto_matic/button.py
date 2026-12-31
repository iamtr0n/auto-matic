"""Start and stop by hand, from a dashboard or by voice."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import RoverEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    add([Press(entry.runtime_data, key) for key in ("start", "quick_look", "find_pet", "stop")])


class Press(RoverEntity, ButtonEntity):
    async def async_press(self) -> None:
        if self.translation_key == "stop":
            await self.rover.stop(home=True)
        elif self.translation_key == "find_pet":
            await self.rover.find_pet(self._context)
        elif self.translation_key == "start":
            self.rover.start("protocol", "Started by hand", by=self._context)
        else:
            self.rover.start("quick", "Quick look", by=self._context)
