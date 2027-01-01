"""Find the pet: cameras first, then the robot, from several sides, and it stops when the pet is found."""

import asyncio

import pytest
from homeassistant.components.media_source import async_resolve_media
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from PIL import Image
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.auto_matic import rules

SEES = "binary_sensor.den_animal"


def eyes(hass, robot):
    async def look(call):
        assert "pet" in call.data["structure"]
        number = int(call.data["attachments"][0]["media_content_id"].rpartition("/")[2].split(".")[0]) - 1
        found = f"p{number}" in robot.pets
        return {"data": {"person": False, "pet": found, "note": "Asleep on the couch" if found else "Nothing"}}

    hass.services.async_register("ai_task", "generate_data", look, supports_response=SupportsResponse.ONLY)


def camera(hass, area="Living room"):
    entities = er.async_get(hass)
    entities.async_get_or_create("binary_sensor", "cam", "1", suggested_object_id="den_animal")
    entities.async_update_entity(SEES, area_id=ar.async_get(hass).async_get_or_create(area).id)
    hass.states.async_set(SEES, "off")


def test_trips_fit_and_the_last_place_comes_first():
    trips = rules.search(["Living room couch left", "Bed"], ["Kitchen", "Hall", "Living room"], ["Living room", "Office"], "Living Room")
    assert [rules.name_of(s) for t in trips for s in t] == ["Living room couch left", "Living room", "Bed", "Kitchen", "Hall", "Office"]
    assert all(sum(s.get("look_around", 1) for s in t) <= 12 for t in trips)
    assert trips[0][0] == {"viewpoint": "Living room couch left"} and trips[0][1] == {"viewpoint": "Living room", "look_around": 4}  # the couch only from the front
    assert trips[0][3] == {"viewpoint": "Kitchen", "look_around": 4}
    assert rules.search([], [], [], None) == []
    assert [len(t) for t in rules.search([f"Spot {n}" for n in range(30)], [], [], None)] == [12, 12, 6]
    assert {rules.name_of({"viewpoint": n}) for n in ("Couch", "Couch · 2", "Couch · 3")} == {"Couch"}


async def test_it_stops_at_the_photo_with_the_pet(hass, robot, setup, finish):
    rover, seen = await setup(ai_task="ai_task.eyes", pet_spots=["Couch left", "Couch right", "Couch right · 2"]), async_capture_events(hass, "auto_matic_pet")
    eyes(hass, robot)
    robot.pet_at = ("Couch right · 2", 0)
    await hass.services.async_call("button", "press", {"entity_id": "button.automatic_find_the_pet"}, blocking=True)
    await finish(rover)
    assert len(robot.trips) == 1 and robot.trips[0][:3] == [{"viewpoint": "Couch left"}, {"viewpoint": "Couch right"}, {"viewpoint": "Couch right · 2"}]
    assert rover.state == "done" and len(rover.phones) == 1
    told = rover.phones[0].data
    assert "Couch right" in told["message"] and "Asleep on the couch" in told["message"] and "/mid/03.webp" in told["data"]["image"]
    assert seen[0].data["where"] == "Couch right" and seen[0].data["by_robot"]


async def test_a_pet_next_to_a_person_gets_a_closer_look(hass, robot, setup, finish):
    rover, asked = await setup(ai_task="ai_task.eyes", pet_spots=["Couch"], spots=[], rooms=[]), []

    async def look(call):
        asked.append(call.data["attachments"][0]["media_content_id"])
        closer = "/zoom/" in asked[-1]
        media = await async_resolve_media(hass, asked[-1], None)
        assert Image.open(media.path).size[0] <= 960
        return {"data": {"person": not closer, "pet": closer, "note": "Back end above the couch" if closer else "Person on couch"}}

    hass.services.async_register("ai_task", "generate_data", look, supports_response=SupportsResponse.ONLY)
    await hass.services.async_call("auto_matic", "find_pet", {}, blocking=True)
    await finish(rover)
    photo = rover.run["photos"][0]
    assert len(asked) == 2 and photo["pet"] and photo["person"] and "Back end above the couch" in photo["note"]


async def test_not_found_says_where_it_was_last(hass, robot, setup, finish):
    camera(hass)
    rover = await setup(ai_task="ai_task.eyes", pet_sensors=[SEES], spots=[])
    eyes(hass, robot)
    for state in ("on", "off"):
        hass.states.async_set(SEES, state)
        await hass.async_block_till_done()
    await hass.services.async_call("auto_matic", "find_pet", {}, blocking=True)
    await finish(rover)
    assert robot.trips[0][0] == {"room": "Living room"}
    text = rover.phones[0].data["message"]
    assert "No photo shows your pet" in text and "Last seen by a camera: Living room" in text
    assert "couch" in text and "add a spot" in text


async def test_no_couch_hint_when_a_place_was_taught(hass, robot, setup, finish):
    rover = await setup(ai_task="ai_task.eyes", pet_spots=["Couch left"], spots=[], rooms=[])
    eyes(hass, robot)
    await hass.services.async_call("auto_matic", "find_pet", {}, blocking=True)
    await finish(rover)
    assert "No photo shows your pet" in (text := rover.phones[0].data["message"]) and "add a spot" not in text


async def test_a_camera_that_sees_it_keeps_the_robot_home(hass, robot, setup):
    camera(hass)
    rover = await setup(pet_sensors=[SEES])
    hass.states.async_set(SEES, "on")
    await hass.async_block_till_done()
    await hass.services.async_call("auto_matic", "find_pet", {}, blocking=True)
    assert not robot.trips and "Living room: a camera sees it right now" in rover.phones[0].data["message"]


async def test_a_camera_sees_it_while_the_robot_looks(hass, robot, setup, finish):
    camera(hass)
    rover, robot.hold = await setup(pet_sensors=[SEES]), asyncio.Event()
    await rover.find_pet()
    await asyncio.sleep(0.05)
    with pytest.raises(HomeAssistantError):
        await rover.find_pet()
    for state in ("unavailable", "on"):  # back online: that is not a sighting
        hass.states.async_set(SEES, state)
        await asyncio.sleep(0.05)
    assert rover.running
    for state in ("off", "on"):
        hass.states.async_set(SEES, state)
        await asyncio.sleep(0.05)
    await finish(rover)
    assert len(robot.trips) == 1 and len(robot.docks) == 1 and rover.state == "done"
    assert "a camera sees it right now" in rover.phones[0].data["message"]


async def test_stop_ends_the_search(hass, robot, setup):
    rover, robot.hold = await setup(), asyncio.Event()
    await rover.find_pet()
    await asyncio.sleep(0.05)
    await rover.stop()
    assert rover.state == "stopped" and robot.docks and not rover.phones and rover._pet is None


async def test_without_ai_it_does_not_claim_anything(hass, robot, setup, finish):
    rover = await setup()
    await rover.find_pet()
    await finish(rover)
    text = rover.phones[0].data["message"]
    assert "cannot recognise a pet" in text and "No photo shows" not in text


async def test_the_setup_page(hass, robot, setup):
    rover = await setup()
    options = hass.config_entries.options
    flow = await options.async_init(rover.entry.entry_id)
    flow = await options.async_configure(flow["flow_id"], {"next_step_id": "pet"})
    done = await options.async_configure(flow["flow_id"], {"ai_task": "ai_task.eyes", "pet_spots": ["Couch left"], "pet_sensors": [SEES]})
    await hass.async_block_till_done()  # saving reloads AutoMatic
    assert done["data"]["pet_spots"] == ["Couch left"] and done["data"]["pet_sensors"] == [SEES] and done["data"]["ai_task"] == "ai_task.eyes"
