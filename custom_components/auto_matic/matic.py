"""Everything AutoMatic needs from the Matic integration besides the photo trips, in one place.

That integration is the connection to the robot, nothing more: nobody has to open its pages to use AutoMatic.
"""

from __future__ import annotations

import logging
import math

import voluptuous as vol
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, UnknownFlow
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.http import current_request
from homeassistant.helpers.translation import async_get_exception_message
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import ASIDE, FORGET_PLACE, MATIC, MINE, SAVE_PLACE, TRIP
from .rules import key

_LOGGER = logging.getLogger(__name__)
ALLOWED = "photo_allow_unattended"  # that integration's own switch for photo trips, off until someone says yes


def words(err: Exception) -> str:
    """The sentence for people. Some errors of that integration carry only its key, such as viewpoint_name_is_room."""
    code, domain = getattr(err, "translation_key", None), getattr(err, "translation_domain", None)
    if code and domain and (text := async_get_exception_message(domain, code, err.translation_placeholders)) != code:  # type: ignore[attr-defined]
        return f"{text.rstrip('.')}."
    return str(err)


async def async_problem(hass: HomeAssistant) -> str | None:
    """What is missing before the robot can be asked for anything."""
    if hass.services.has_service(MATIC, TRIP) and hass.services.has_service(MATIC, SAVE_PLACE):
        return None
    try:
        await async_get_integration(hass, MATIC)
    except IntegrationNotFound:
        return "not_installed"
    if not (entries := hass.config_entries.async_entries(MATIC)):
        return "not_paired"
    return "too_old" if any(e.state is ConfigEntryState.LOADED for e in entries) else "not_running"


def entry_of(hass: HomeAssistant, robot: str):
    entity = er.async_get(hass).async_get(robot)
    return hass.config_entries.async_get_entry(entity.config_entry_id) if entity and entity.config_entry_id else None


def photos_off(hass: HomeAssistant, robot: str | None) -> bool:
    """Only true when it is certain. Without a robot yet: true when one of them has photo trips off."""
    entries = [entry_of(hass, robot)] if robot else hass.config_entries.async_loaded_entries(MATIC)
    return any(e is not None and not e.options.get(ALLOWED) for e in entries)


async def async_allow_photos(hass: HomeAssistant, robot: str) -> bool:
    """Someone ticked the box: answer that integration's own privacy page. Its other answers, such as no-photo rooms, stay as they are."""
    if (entry := entry_of(hass, robot)) is None:
        return False
    flows, flow = hass.config_entries.options, None
    try:
        flow = await flows.async_init(entry.entry_id)
        flow = await flows.async_configure(flow["flow_id"], {"next_step_id": "photo_settings"})
        flow = await flows.async_configure(flow["flow_id"], {ALLOWED: True})
    except Exception as err:  # noqa: BLE001 - another version of that page: the caller says where to turn it on
        _LOGGER.warning("Photo trips could not be turned on: %r", err)
    if flow and flow["type"] is not FlowResultType.CREATE_ENTRY:
        try:
            flows.async_abort(flow["flow_id"])
        except UnknownFlow:
            pass
    return bool(entry.options.get(ALLOWED))


async def async_free(hass: HomeAssistant, robot: str, photos: set[str]) -> bool:
    """Delete these photos from the robot, for someone who said yes to that in the setup. Home Assistant keeps its copies: that integration checks each one before it asks the robot.

    shortcut: there is no public action for it, so this looks inside. When that stops working the robot is full after about ten photos.
    """
    try:
        library = entry_of(hass, robot).runtime_data.photos  # type: ignore[union-attr]
        await library.async_clear_from_robot(photos, len(photos), lambda: True)
    except Exception as err:  # noqa: BLE001 - tried again with the next photo
        _LOGGER.warning("Photos could not be removed from the robot, which holds only about ten: %r", err)
        return False
    return True


def places(hass: HomeAssistant) -> list[str]:
    """Photo spots that already exist, only to choose from: someone may have saved them for something else.

    shortcut: there is no public list of them. When this look inside stops working the names can still be typed.
    """
    try:
        return [str(spot.name) for entry in hass.config_entries.async_loaded_entries(MATIC) for spot in entry.runtime_data.viewpoints.all if not str(spot.name).startswith(MINE)]
    except (AttributeError, TypeError):
        return []


def homes(hass: HomeAssistant, robot: str) -> dict[str, str]:
    """The room each photo spot is in.

    shortcut: no public action tells it, so this looks inside. When that stops working a room is visited besides its spot, as before.
    """
    try:
        rooms = hass.states.get(robot).attributes["rooms"]  # type: ignore[union-attr]
        return {key(spot.name): rooms[spot.room_id] for spot in entry_of(hass, robot).runtime_data.viewpoints.all if spot.room_id in rooms}  # type: ignore[union-attr]
    except (AttributeError, KeyError, TypeError):
        return {}


async def async_save_place(hass: HomeAssistant, robot: str, name: str, *, toward: bool = False, at: dict[str, float] | None = None, who: Context | None = None) -> list[str]:
    """Save where the robot stands, or a place pointed at on the map (at: x, y, heading). The action wants to know which administrator asks: the one who has the page open.

    toward: it faces a couch or bed, so also save a view a bit to the left and a bit to the right from the same place. Nobody aims exactly.
    """
    if not hass.services.has_service(MATIC, SAVE_PLACE):
        raise HomeAssistantError("The connection to the robot is not running.")
    request = current_request.get()
    user = request.get(KEY_HASS_USER) if request else None
    who, saved = who or Context(user_id=user.id if user else None), [name]
    await hass.services.async_call(MATIC, SAVE_PLACE, {"entity_id": robot, "name": name, **(at or {})}, blocking=True, context=who)
    if toward:
        try:
            # shortcut: no public action tells where a spot is, so this looks inside. When that stops working the place keeps its one view.
            spot = next(s for s in entry_of(hass, robot).runtime_data.viewpoints.all if s.name == name)  # type: ignore[union-attr]
            for end, turn in ASIDE.items():
                view = {"name": name + end, "x": spot.x, "y": spot.y, "heading": math.degrees(spot.heading) + turn}
                await hass.services.async_call(MATIC, SAVE_PLACE, {"entity_id": robot, **view}, blocking=True, context=who)
                saved.append(view["name"])
        except Exception as err:  # noqa: BLE001 - the straight view is saved
            _LOGGER.warning("Not every view of %s could be saved: %r", name, err)
    return saved


async def async_forget_place(hass: HomeAssistant, robot: str, name: str, who: Context) -> None:
    """Delete a place and the extra views that belong to it."""
    there = {str(spot.name) for spot in entry_of(hass, robot).runtime_data.viewpoints.all}  # type: ignore[union-attr]
    for view in (name, *(name + end for end in ASIDE)):
        if view in there:
            await hass.services.async_call(MATIC, FORGET_PLACE, {"entity_id": robot, "viewpoint": view}, blocking=True, context=who)


async def async_move_place(hass: HomeAssistant, robot: str, name: str, at: dict[str, float], who: Context, *, toward: bool) -> list[str]:
    """That integration cannot move a spot, so delete and save. When it refuses the new place, the old one comes back."""
    spots = {str(spot.name): spot for spot in entry_of(hass, robot).runtime_data.viewpoints.all}  # type: ignore[union-attr]
    before = [spots[view] for view in (name, *(name + end for end in ASIDE)) if view in spots]
    await async_forget_place(hass, robot, name, who)
    try:
        return await async_save_place(hass, robot, name, toward=toward, at=at, who=who)
    except (HomeAssistantError, vol.Invalid):
        for spot in before:
            await hass.services.async_call(MATIC, SAVE_PLACE, {"entity_id": robot, "name": spot.name, "x": spot.x, "y": spot.y, "heading": math.degrees(spot.heading)}, blocking=True, context=who)
        raise


async def async_save_room(hass: HomeAssistant, robot: str, room: str, who: Context) -> str | None:
    """Save where the robot stands in this room, asked for by the administrator who started this run. For anybody else the integration refuses."""
    name = f"{MINE}{room}"[:64]
    for again in (True, False):
        try:
            await hass.services.async_call(MATIC, SAVE_PLACE, {"entity_id": robot, "name": name}, blocking=True, context=who)
            return name
        except (HomeAssistantError, vol.Invalid) as err:
            if not again or getattr(err, "translation_key", None) != "viewpoint_name_taken":
                _LOGGER.info("No photo spot saved in %s: %r", room, err)
                return None
        try:  # its own spot from before, on an older map
            await hass.services.async_call(MATIC, FORGET_PLACE, {"entity_id": robot, "viewpoint": name}, blocking=True, context=who)
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.info("The old photo spot in %s stays: %r", room, err)
            return None
    return None
