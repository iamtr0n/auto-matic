import asyncio
import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import voluptuous as vol
import yaml
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState, ConfigFlow, OptionsFlow
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.http import current_request
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockModule, async_capture_events, async_fire_time_changed, mock_config_flow, mock_integration, mock_platform

from custom_components.auto_matic import matic as link

from .conftest import ROBOT

HERE = Path(__file__).parent.parent / "custom_components" / "auto_matic"


async def test_setup_on_screen_then_change_it(hass, robot, setup):
    flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"robot": ROBOT})
    assert flow["errors"] == {"base": "no_stops"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"robot": ROBOT, "rooms": ["Hall"]})
    assert flow["step_id"] == "alarm"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"alarm_mode": "built_in"})
    assert flow["step_id"] == "built_in"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"auto_arm": True})
    assert flow["errors"] == {"people": "no_people"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"auto_arm": False})
    assert flow["step_id"] == "checks"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"checks": ["away"], "checks_tell": "odd"})
    assert flow["errors"] == {"people": "no_people"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"checks": ["night"], "night_at": "03:00:00", "checks_tell": "always"})
    assert flow["step_id"] == "alerts"


async def test_the_robot_and_its_rooms_are_filled_in(hass, robot):
    known = er.async_get(hass).async_get_or_create("vacuum", "matic_robot", "one", suggested_object_id="only_one")
    hass.states.async_set(known.entity_id, "docked", {"rooms": {"a": "Kitchen", "b": "Den"}})
    flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    shown = {str(k): (k.description or {}).get("suggested_value") for k in flow["data_schema"].schema}
    assert shown["robot"] == known.entity_id and shown["rooms"] == ["Kitchen", "Den"]


async def test_each_alarm_choice_leads_to_its_own_page(hass, robot):
    for mode, page in (("none", "checks"), ("existing", "panel"), ("built_in", "built_in")):
        flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"robot": ROBOT, "rooms": ["Den"]})
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"alarm_mode": mode})
        assert flow["step_id"] == page
        if mode == "none":
            flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"checks_tell": "odd"})
        assert mode != "none" or flow["step_id"] == "alerts" and "person_alarm" not in flow["data_schema"].schema


async def test_no_matic(hass):
    flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    assert flow["type"] is FlowResultType.ABORT and flow["reason"] == "not_installed"


async def test_each_missing_piece_has_its_own_words(hass, robot, setup):
    rover, issues = await setup(), ir.async_get(hass)
    assert not issues.async_get_issue("auto_matic", "connection")
    hass.services.async_remove("matic_robot", "save_photo_viewpoint")
    found = patch("custom_components.auto_matic.matic.async_get_integration")
    with found:
        assert await link.async_problem(hass) == "not_paired"
        entry = MockConfigEntry(domain="matic_robot", state=ConfigEntryState.SETUP_RETRY)
        entry.add_to_hass(hass)
        assert await link.async_problem(hass) == "not_running"
        entry.mock_state(hass, ConfigEntryState.LOADED)
        assert await link.async_problem(hass) == "too_old"
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
        await hass.async_block_till_done()
        assert issues.async_get_issue("auto_matic", "connection").translation_key == "too_old"
        rover.start("quick", "Quick look")
        await asyncio.gather(rover._task)
        await hass.async_block_till_done()
    assert not robot.trips and "connection to the robot is missing" in rover.phones[0].data["message"]
    hass.services.async_register("matic_robot", "save_photo_viewpoint", robot.save)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=12))
    await hass.async_block_till_done()
    assert not issues.async_get_issue("auto_matic", "connection")
    words = json.loads((HERE / "strings.json").read_text())
    assert set(words["issues"]) == set(words["config"]["abort"]) - {"single_instance_allowed"}


async def test_a_robot_that_is_offline(hass, robot, setup, finish):
    rover = await setup()
    hass.states.async_set(ROBOT, "unavailable")
    rover.start("quick", "Quick look")
    await finish(rover)
    assert not robot.trips and "not connected" in rover.phones[0].data["message"]


async def test_photos_are_allowed_from_our_own_page_and_only_after_a_yes(hass, robot):
    class Privacy(OptionsFlow):
        """The pages of the Matic integration."""

        async def async_step_init(self, _=None):
            return self.async_show_menu(step_id="init", menu_options=["photo_settings"])

        async def async_step_photo_settings(self, given=None):
            if given is not None:
                return self.async_create_entry(data={**self.config_entry.options, **given}) if map_ready else self.async_show_form(step_id="photo_settings", errors={"base": "no_map"})
            now = self.config_entry.options
            return self.async_show_form(step_id="photo_settings", data_schema=vol.Schema({vol.Optional(link.ALLOWED, default=False): bool, vol.Optional("photo_no_photo_rooms", default=now["photo_no_photo_rooms"]): list}))

    class Matic(ConfigFlow):
        @staticmethod
        def async_get_options_flow(_entry):
            return Privacy()

    mock_integration(hass, MockModule("matic_robot"))
    mock_platform(hass, "matic_robot.config_flow", None)
    entry, map_ready = MockConfigEntry(domain="matic_robot", state=ConfigEntryState.LOADED, options={"photo_no_photo_rooms": ["bath"]}), False
    entry.add_to_hass(hass)
    known = er.async_get(hass).async_get_or_create("vacuum", "matic_robot", "one", suggested_object_id="one", config_entry=entry)
    start = lambda: hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    given = {"robot": known.entity_id, "rooms": ["Den"]}
    with mock_config_flow("matic_robot", Matic):
        flow = await start()
        assert "photos" in flow["data_schema"].schema
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], given)
        assert flow["step_id"] == "alarm" and link.ALLOWED not in entry.options
        flow = await start()
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], given | {"photos": True})
        assert flow["errors"] == {"photos": "photos_still_off"} and not hass.config_entries.options.async_progress()
        map_ready = True
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], given | {"photos": True})
        assert flow["step_id"] == "alarm" and entry.options == {link.ALLOWED: True, "photo_no_photo_rooms": ["bath"]}
        assert "photos" not in (await start())["data_schema"].schema


async def test_an_emptied_field_stays_empty(hass, robot, setup):
    rover = await setup(alarm_mode="built_in", code="1234", doors=["binary_sensor.door"])
    menu = await hass.config_entries.options.async_init(rover.entry.entry_id)
    page = await hass.config_entries.options.async_configure(menu["flow_id"], {"next_step_id": "alarm"})
    await hass.config_entries.options.async_configure(page["flow_id"], {"alarm_mode": "built_in"})
    await hass.async_block_till_done()
    config = rover.entry.runtime_data.config
    assert config["code"] == "" and config["doors"] == [] and config["spots"] == ["Front door", "Kitchen"]


async def test_teach_it_a_place(hass, robot, setup, hass_admin_user):
    rover, options = await setup(pet_spots=["Bed"]), hass.config_entries.options

    async def teach(name, use):
        flow = await options.async_init(rover.entry.entry_id)
        flow = await options.async_configure(flow["flow_id"], {"next_step_id": "place"})
        return await options.async_configure(flow["flow_id"], {"name": name, "use": use})

    assert (await teach("Couch", "pet"))["errors"] == {"base": "on_dock"} and not robot.saved
    hass.states.async_set(ROBOT, "idle")
    robot.refuse = "Couch is the name of a room."
    token = current_request.set({KEY_HASS_USER: hass_admin_user})
    refused = await teach("Couch", "pet")
    assert refused["errors"] == {"base": "not_saved"} and robot.refuse in refused["description_placeholders"]["why"]
    robot.refuse = None
    await teach(" Couch ", "pet")
    assert robot.saved == [("Couch", hass_admin_user.id)] and rover.entry.options["pet_spots"] == ["Bed", "Couch"]
    await teach("Back door", "always")
    current_request.reset(token)
    assert rover.entry.options["spots"] == ["Front door", "Kitchen", "Back door"] and rover.entry.options["pet_spots"] == ["Bed", "Couch"]
    await hass.async_block_till_done()  # it reloads after every place


async def test_a_pet_place_also_looks_a_bit_left_and_right(hass, robot, setup, hass_admin_user, monkeypatch):
    rover, options = await setup(), hass.config_entries.options
    spot = SimpleNamespace(name="Couch", x=1.0, y=2.0, heading=0.0)
    monkeypatch.setattr(link, "entry_of", lambda *_: SimpleNamespace(options={}, runtime_data=SimpleNamespace(viewpoints=SimpleNamespace(all=[spot]))))
    calls = async_capture_events(hass, "call_service")
    hass.states.async_set(ROBOT, "idle")
    token = current_request.set({KEY_HASS_USER: hass_admin_user})
    for name, use in (("Couch", "pet"), ("Hall", "always")):
        flow = await options.async_init(rover.entry.entry_id)
        flow = await options.async_configure(flow["flow_id"], {"next_step_id": "place"})
        await options.async_configure(flow["flow_id"], {"name": name, "use": use})
    current_request.reset(token)
    assert rover.entry.options["pet_spots"] == ["Couch", "Couch · 2", "Couch · 3"] and rover.entry.options["spots"][-1] == "Hall"
    views = [e.data["service_data"] for e in calls if "heading" in e.data["service_data"]]
    assert [(v["x"], v["y"], v["heading"]) for v in views] == [(1.0, 2.0, 40.0), (1.0, 2.0, -40.0)]
    await hass.async_block_till_done()  # it reloads after every place


async def test_old_photo_spots_are_offered_but_never_used_by_themselves(hass, robot, setup):
    matic = MockConfigEntry(domain="matic_robot", state=ConfigEntryState.LOADED)
    matic.runtime_data = SimpleNamespace(viewpoints=SimpleNamespace(all=[SimpleNamespace(name="Holiday photo")]))
    matic.add_to_hass(hass)
    rover = await setup()
    flow = await hass.config_entries.options.async_init(rover.entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "robot"})
    fields = {str(k): (v, (k.description or {}).get("suggested_value")) for k, v in flow["data_schema"].schema.items()}
    assert fields["spots"][0].config["options"] == ["Holiday photo"] and "Holiday photo" not in fields["spots"][1]
    matic.runtime_data = None  # another version of that integration: the names can still be typed
    assert link.places(hass) == []


def test_every_action_has_its_words():
    actions, words = yaml.safe_load((HERE / "services.yaml").read_text()), json.loads((HERE / "strings.json").read_text())
    assert set(actions) == set(words["services"])
    for name, action in actions.items():
        assert set((action or {}).get("fields", {})) == set(words["services"][name].get("fields", {}))
    assert (HERE / "strings.json").read_text() == (HERE / "translations" / "en.json").read_text()


def test_an_error_without_words_keeps_its_own(hass):
    assert link.words(HomeAssistantError("Plain words")) == "Plain words"
    assert link.words(HomeAssistantError("some_key", translation_domain="nobody", translation_key="some_key")) == "some_key"
