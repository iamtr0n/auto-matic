"""Photos and the list of runs, for people who may see the AutoMatic sensor."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import store
from .const import DOMAIN
from .drive import ACTIONS, Drive
from .matic import words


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


@callback
def drive_commands(hass: HomeAssistant, drive: Drive) -> None:
    """Driving by hand: one command to follow along, and one for each thing to do. Administrators only."""

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/drive"})
    @websocket_api.require_admin
    @callback
    def watch(_hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        connection.send_result(msg["id"])
        connection.subscriptions[msg["id"]] = drive.listen(lambda news: connection.send_message(websocket_api.event_message(msg["id"], news)))

    websocket_api.async_register_command(hass, watch)

    def add(name: str) -> None:
        fields, act = ACTIONS[name]

        @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/drive/{name}", **fields})
        @websocket_api.require_admin
        @websocket_api.async_response
        async def do(_hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
            try:
                await act(drive, msg, connection.context(msg))
            except (HomeAssistantError, vol.Invalid) as err:
                connection.send_error(msg["id"], websocket_api.ERR_HOME_ASSISTANT_ERROR, words(err))
            else:
                connection.send_result(msg["id"])

        websocket_api.async_register_command(hass, do)

    for name in ACTIONS:
        add(name)
