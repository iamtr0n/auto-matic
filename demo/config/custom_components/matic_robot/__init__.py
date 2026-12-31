"""A stand-in for the real Matic integration, so AutoMatic can be tried without a robot. Drawn photos, same action and event."""

import asyncio
from datetime import timedelta
from pathlib import Path

import voluptuous as vol
from aiohttp import web
from homeassistant.components.ai_task.const import DATA_COMPONENT
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .eyes import Eyes

DOMAIN = "matic_robot"
ROBOT = "vacuum.demo_robot"
CONFIG_SCHEMA = vol.Schema({DOMAIN: {vol.Optional("seconds", default=1.0): vol.Coerce(float)}}, extra=vol.ALLOW_EXTRA)
PHOTOS = Path(__file__).parent / "photos"


class Photo(HomeAssistantView):
    url, name = "/api/matic_robot/photo/demo/{photo_id}", "api:matic_robot:photo"

    async def get(self, request, photo_id):
        room = photo_id.partition("-")[2]
        file = PHOTOS / f"{room}.jpg"
        return web.FileResponse(file) if room.replace("_", "").isalpha() and file.exists() else web.Response(status=404)


async def async_setup(hass: HomeAssistant, config) -> bool:
    hass.http.register_view(Photo())
    trips, seconds, number = [0], config[DOMAIN]["seconds"], [0]

    async def trip(call):
        if not hass.config_entries.async_entries(DOMAIN)[0].options.get("photo_allow_unattended"):
            raise HomeAssistantError("Photo trips are off.")
        trips[0] += 1
        result = {"entity_id": ROBOT, "photos": [], "missed": []}
        for stop in call.data["stops"]:
            place = (stop.get("viewpoint") or stop["room"]).removeprefix("AutoMatic ")
            room = place.lower().replace(" ", "_")
            for turn in range(stop.get("look_around", 1)):
                await asyncio.sleep(seconds)
                number[0] += 1
                person = room == "kitchen" and turn == 0 and hass.states.is_state("input_boolean.someone_in_the_kitchen", "on") and trips[0] % 2 == 0
                pet = room == "living_room" and hass.states.is_state("input_boolean.dog_on_the_couch", "on")
                url = f"/api/matic_robot/photo/demo/{number[0]}-{room}{'_person' if person else '_pet' if pet else ''}"
                photo = {**({"viewpoint": stop["viewpoint"], "heading": 90.0 * turn} if "viewpoint" in stop else {}), "room": place, "photo_id": str(number[0]), "captured_at": dt_util.utcnow().isoformat(), "url": url}
                result["photos"].append(photo | {"url": async_sign_path(hass, url, timedelta(days=1), use_content_user=True)})
                hass.bus.async_fire("matic_robot_photo_taken", {"entity_id": ROBOT, **photo})
        return {"robots": [result]}

    hass.services.async_register(
        DOMAIN, "run_photo_tour", trip,
        vol.Schema({vol.Required("entity_id"): cv.entity_id, vol.Required("stops"): [dict], vol.Optional("full_resolution"): bool, vol.Optional("report_failures"): bool, vol.Optional("skip_cooldown"): bool}),
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def save(call):
        user = await hass.auth.async_get_user(call.context.user_id or "")
        if user is None or not user.is_admin:
            raise Unauthorized(context=call.context)
        if call.data["name"].lower() in rooms:
            raise HomeAssistantError(f"{call.data['name']} is the name of a room.")

    rooms = {"living room", "kitchen", "hallway", "office"}
    hass.services.async_register(DOMAIN, "save_photo_viewpoint", save, vol.Schema({vol.Required("entity_id"): cv.entity_id, vol.Required("name"): str}))
    await hass.data[DATA_COMPONENT].async_add_entities([Eyes()])  # AI Task knows only set-up entries, a demo has none
    return True


async def async_setup_entry(hass: HomeAssistant, entry) -> bool:
    await hass.config_entries.async_forward_entry_setups(entry, ["vacuum"])
    return True
