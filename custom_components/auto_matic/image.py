"""The newest photo of a run."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import store
from .entity import RoverEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    add([Latest(hass, entry.runtime_data)])


class Latest(RoverEntity, ImageEntity):
    _attr_content_type = "image/jpeg"

    def __init__(self, hass: HomeAssistant, rover) -> None:
        ImageEntity.__init__(self, hass)
        RoverEntity.__init__(self, rover, "latest_photo")
        self._shown: tuple[str, str] | None = None

    @callback
    def async_write_ha_state(self) -> None:
        run = self.rover.run
        if run and run["photos"] and (run["id"], run["photos"][-1]["file"]) != self._shown:
            self._shown = (run["id"], run["photos"][-1]["file"])
            self._attr_image_last_updated = dt_util.utcnow()
        super().async_write_ha_state()

    async def async_image(self) -> bytes | None:
        if not self._shown:
            return None
        found = await self.hass.async_add_executor_job(store.path, self.rover.root, self._shown[0], "mid", self._shown[1])
        return await self.hass.async_add_executor_job(found.read_bytes) if found else None
