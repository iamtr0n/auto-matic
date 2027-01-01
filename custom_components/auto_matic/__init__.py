"""AutoMatic: your Matic robot looks around the house when something happens.

It adds nothing to the robot. It only asks the Matic integration (ProspectOre/matic-home-assistant) for its own photo trips.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.frontend import add_extra_js_url, async_panel_exists, async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import matic
from .checks import Checks
from .const import ALARM_EXISTING, CONF_ALARM_MODE, CONF_PANEL, CONF_PEOPLE, CONF_PERSON_SENSORS, CONF_PET_SENSORS, DOMAIN, DRIVE, MATIC_IN_HACS, PLATFORMS
from .drive import Drive
from .http import PhotoView, allowed, drive_commands, ws_runs
from .rover import Rover

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
type RoverConfigEntry = ConfigEntry[Rover]
PICTURES = f"/{DOMAIN}/setup"
PAGE = "auto-matic"


async def async_serve_pictures(hass: HomeAssistant) -> str:
    """The moving pictures of the setup pages. They are needed before anything is set up."""
    if not hass.data.get(PICTURES):
        hass.data[PICTURES] = True
        await hass.http.async_register_static_paths([StaticPathConfig(PICTURES, str(Path(__file__).parent / "www" / "setup"), False)])
    return PICTURES


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    hass.http.register_view(PhotoView())
    websocket_api.async_register_command(hass, ws_runs)
    card = f"/{DOMAIN}/auto-matic-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(card, str(Path(__file__).parent / "www" / "auto-matic-card.js"), True)])
    version = (await async_get_integration(hass, DOMAIN)).version
    add_extra_js_url(hass, f"{card}?v={version}")
    # The version is part of the address, so that a browser never mixes the files of two versions.
    await hass.http.async_register_static_paths([StaticPathConfig(f"/{DOMAIN}/{version}", str(Path(__file__).parent / "www" / "page"), True)])
    drive = hass.data[DRIVE] = Drive(hass)
    await drive.load()
    drive_commands(hass, drive)

    def rover() -> Rover:
        if entry := next(iter(hass.config_entries.async_loaded_entries(DOMAIN)), None):
            return entry.runtime_data
        raise HomeAssistantError("AutoMatic is not set up")

    async def start(call: ServiceCall) -> None:
        # From an automation there is no user: that is a trigger, not somebody's button.
        rover().start("protocol", call.data["reason"], first=call.data.get("first"), sent=call.context.user_id is None, by=call.context)

    async def quick_look(call: ServiceCall) -> None:
        rover().start("quick", "Quick look", first=call.data.get("first"), by=call.context)

    async def patrol(call: ServiceCall) -> None:
        rover().start("patrol", "Patrol", minutes=call.data["minutes"], by=call.context)

    async def find_pet(call: ServiceCall) -> None:
        await rover().find_pet(call.context)

    async def stop(_call: ServiceCall) -> None:
        await rover().stop(home=True)

    async def person_seen(call: ServiceCall) -> None:
        await rover().seen(call.data["where"], call.data["note"], asked=True)

    async def judge(call: ServiceCall) -> None:
        await rover().judge(call.data["run"], call.data["real"])

    async def test_alert(_call: ServiceCall) -> None:
        await rover().alert.push("TEST: Person seen", "This is what an alert looks like. Nothing happened.", urgent=True)

    def guarded(action):
        async def checked(call: ServiceCall) -> None:
            if call.context.user_id:
                user = await hass.auth.async_get_user(call.context.user_id)
                if user is None or not allowed(hass, user, POLICY_CONTROL):
                    raise Unauthorized(context=call.context, permission=POLICY_CONTROL)
            await action(call)

        return checked

    for name, action, fields in (
        ("start", start, {vol.Optional("reason", default="Started by an automation"): vol.All(cv.string, vol.Length(max=100)), vol.Optional("first"): cv.string}),
        ("quick_look", quick_look, {vol.Optional("first"): cv.string}),
        ("patrol", patrol, {vol.Optional("minutes", default=15): vol.All(vol.Coerce(int), vol.Range(5, 60))}),
        ("find_pet", find_pet, {}),
        ("stop", stop, {}),
        ("person_seen", person_seen, {vol.Required("where"): vol.All(cv.string, vol.Length(max=60)), vol.Optional("note", default=""): vol.All(cv.string, vol.Length(max=120))}),
        ("judge", judge, {vol.Required("run"): cv.string, vol.Required("real"): cv.boolean}),
        ("test_alert", test_alert, {}),
    ):
        hass.services.async_register(DOMAIN, name, guarded(action), vol.Schema(fields))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RoverConfigEntry) -> bool:
    rover = entry.runtime_data = Rover(hass, entry)
    await rover.load()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if not async_panel_exists(hass, PAGE):  # it stays while AutoMatic reloads, or the open page would close
        version = (await async_get_integration(hass, DOMAIN)).version
        await panel_custom.async_register_panel(hass, PAGE, "auto-matic-page", sidebar_title="AutoMatic", sidebar_icon="mdi:robot-vacuum", module_url=f"/{DOMAIN}/{version}/page.js")

    @callback
    def alarm(event: Event[EventStateChangedData]) -> None:
        """Your existing alarm: goes when it goes off, and hears about it when someone disarms it."""
        old, new = event.data["old_state"], event.data["new_state"]
        if not old or not new or old.state == new.state:
            return
        if new.state == "triggered" and old.state not in ("unknown", "unavailable"):
            try:
                rover.start("protocol", f"{new.name} went off", sent=True)
            except HomeAssistantError:
                pass  # already out
        elif new.state == "disarmed":
            rover.disarmed()

    @callback
    def person(event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if old and new and (old.state, new.state) == ("off", "on"):
            entry.async_create_task(hass, rover.seen(rover.area_of(new.entity_id) or new.name, f"Seen by {new.name}."))

    @callback
    def pet(event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if old and new and {old.state, new.state} == {"off", "on"}:  # not a camera that comes back online
            rover.pet_seen(new.entity_id, now=new.state == "on")

    async def connected(_now=None) -> None:
        """AutoMatic itself, its alarm and its gallery work without the robot. Say it when the connection is gone, before it is needed."""
        if missing := await matic.async_problem(hass):
            ir.async_create_issue(hass, DOMAIN, "connection", is_fixable=False, severity=ir.IssueSeverity.ERROR, translation_key=missing, translation_placeholders={"hacs": MATIC_IN_HACS})
        else:
            ir.async_delete_issue(hass, DOMAIN, "connection")

    async def left_waiting(_now=None) -> None:
        entry.async_create_background_task(hass, rover.clean.after_restart(), "auto_matic waiting clean")

    entry.async_on_unload(async_at_started(hass, connected))
    entry.async_on_unload(async_at_started(hass, left_waiting))
    entry.async_on_unload(Checks(rover).start())
    entry.async_on_unload(async_track_time_interval(hass, connected, timedelta(minutes=5)))
    # Old photos also go when the robot never runs.
    entry.async_create_background_task(hass, rover.prune(), "auto_matic prune")
    entry.async_on_unload(async_track_time_interval(hass, rover.prune, timedelta(days=1)))
    if rover.config[CONF_ALARM_MODE] == ALARM_EXISTING and rover.config.get(CONF_PANEL):
        entry.async_on_unload(async_track_state_change_event(hass, rover.config[CONF_PANEL], alarm))
    if rover.config[CONF_PEOPLE]:
        entry.async_on_unload(async_track_state_change_event(hass, rover.config[CONF_PEOPLE], rover.came_home))
    if rover.config[CONF_PERSON_SENSORS]:
        entry.async_on_unload(async_track_state_change_event(hass, rover.config[CONF_PERSON_SENSORS], person))
    if rover.config[CONF_PET_SENSORS]:
        entry.async_on_unload(async_track_state_change_event(hass, rover.config[CONF_PET_SENSORS], pet))
    entry.async_on_unload(hass.bus.async_listen("mobile_app_notification_action", rover.alert.pressed))

    async def changed(hass: HomeAssistant, entry: RoverConfigEntry) -> None:
        """New settings, but never in the middle of a round or a countdown."""
        while rover.running or rover.alert.counting:
            await asyncio.sleep(1)
        await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(changed))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RoverConfigEntry) -> bool:
    if entry.disabled_by:
        await hass.data[DRIVE].let_go()
    await entry.runtime_data.stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: RoverConfigEntry) -> None:
    await hass.data[DRIVE].let_go()
    async_remove_panel(hass, PAGE, warn_if_unknown=False)
