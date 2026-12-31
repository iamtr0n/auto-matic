"""Photos and the list of runs, for people who may see the AutoMatic sensor."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import store
from .const import DOMAIN


def _rover(hass: HomeAssistant) -> Any:
    entry = next(iter(hass.config_entries.async_loaded_entries(DOMAIN)), None)
    return entry.runtime_data if entry else None


def allowed(hass: HomeAssistant, user: User, policy: str = POLICY_READ) -> bool:
    entry = next(iter(hass.config_entries.async_loaded_entries(DOMAIN)), None)
    sensor = entry and er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_status")
    return bool(sensor) and user.permissions.check_entity(sensor, policy)


class PhotoView(HomeAssistantView):
    """Needs a login or a signed link."""

    url = "/api/auto_matic/photo/{run}/{size}/{name}"
    name = "api:auto_matic:photo"

    async def get(self, request: web.Request, run: str, size: str, name: str) -> web.StreamResponse:
        hass = request.app[KEY_HASS]
        rover = _rover(hass)
        if rover is None or not allowed(hass, request[KEY_HASS_USER]):
            raise web.HTTPNotFound
        found = await hass.async_add_executor_job(store.path, rover.root, run, size, name)
        if found is None:
            raise web.HTTPNotFound
        return web.FileResponse(found, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@websocket_api.websocket_command({vol.Required("type"): "auto_matic/runs"})
@websocket_api.async_response
async def ws_runs(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    rover = _rover(hass)
    if rover is None or not allowed(hass, connection.user):
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "AutoMatic is not available")
        return
    connection.send_result(msg["id"], await hass.async_add_executor_job(store.runs, rover.root))
