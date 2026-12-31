import json
from pathlib import Path

import yaml
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from .conftest import ROBOT

HERE = Path(__file__).parent.parent / "custom_components" / "auto_matic"


async def test_setup_on_screen_then_change_it(hass, robot, setup):
    flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"robot": ROBOT})
    assert flow["errors"] == {"base": "no_stops"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"robot": ROBOT, "spots": ["Hall"]})
    assert flow["step_id"] == "alarm"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"alarm_mode": "built_in"})
    assert flow["step_id"] == "built_in"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"auto_arm": True})
    assert flow["errors"] == {"people": "no_people"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"auto_arm": False})
    assert flow["step_id"] == "alerts"


async def test_the_robot_and_its_rooms_are_filled_in(hass, robot):
    known = er.async_get(hass).async_get_or_create("vacuum", "matic_robot", "one", suggested_object_id="only_one")
    hass.states.async_set(known.entity_id, "docked", {"rooms": {"a": "Kitchen", "b": "Den"}})
    flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    shown = {str(k): (k.description or {}).get("suggested_value") for k in flow["data_schema"].schema}
    assert shown["robot"] == known.entity_id and shown["rooms"] == ["Kitchen", "Den"]


async def test_each_alarm_choice_leads_to_its_own_page(hass, robot):
    for mode, page in (("none", "alerts"), ("existing", "panel"), ("built_in", "built_in")):
        flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"robot": ROBOT, "rooms": ["Den"]})
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"alarm_mode": mode})
        assert flow["step_id"] == page
        assert mode != "none" or "person_alarm" not in flow["data_schema"].schema


async def test_no_matic(hass):
    flow = await hass.config_entries.flow.async_init("auto_matic", context={"source": "user"})
    assert flow["type"] is FlowResultType.ABORT and flow["reason"] == "no_matic"


async def test_an_emptied_field_stays_empty(hass, robot, setup):
    rover = await setup(alarm_mode="built_in", code="1234", doors=["binary_sensor.door"])
    menu = await hass.config_entries.options.async_init(rover.entry.entry_id)
    page = await hass.config_entries.options.async_configure(menu["flow_id"], {"next_step_id": "alarm"})
    await hass.config_entries.options.async_configure(page["flow_id"], {"alarm_mode": "built_in"})
    await hass.async_block_till_done()
    config = rover.entry.runtime_data.config
    assert config["code"] == "" and config["doors"] == [] and config["spots"] == ["Front door", "Kitchen"]


def test_every_action_has_its_words():
    actions, words = yaml.safe_load((HERE / "services.yaml").read_text()), json.loads((HERE / "strings.json").read_text())
    assert set(actions) == set(words["services"])
    for name, action in actions.items():
        assert set((action or {}).get("fields", {})) == set(words["services"][name].get("fields", {}))
    assert (HERE / "strings.json").read_text() == (HERE / "translations" / "en.json").read_text()
