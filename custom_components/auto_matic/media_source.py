"""Lets an AI Task read one saved photo. Not a way to browse them."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.media_source import MediaSource, MediaSourceItem, PlayMedia, Unresolvable
from homeassistant.core import HomeAssistant

from . import store
from .const import DOMAIN


async def async_get_media_source(hass: HomeAssistant) -> MediaSource:
    return AutoMaticMedia(hass)


class AutoMaticMedia(MediaSource):
    name = "AutoMatic"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(DOMAIN)
        self.hass = hass

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        run, _, name = item.identifier.partition("/")
        found = await self.hass.async_add_executor_job(store.path, Path(self.hass.config.path(DOMAIN)), run, "mid", name)
        if found is None:
            raise Unresolvable("No such photo")
        return PlayMedia(f"/api/{DOMAIN}/photo/{run}/mid/{name}", "image/jpeg", path=found)
