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
        run, _, rest = item.identifier.partition("/")
        size, name = ("zoom", rest.removeprefix("zoom/")) if rest.startswith("zoom/") else ("mid", rest)
        found = await self.hass.async_add_executor_job(store.path, Path(self.hass.config.path(DOMAIN)), run, size, name)
        if found is None:
            raise Unresolvable("No such photo")
        return PlayMedia(f"/api/{DOMAIN}/photo/{run}/{size}/{name}", "image/jpeg", path=found)
