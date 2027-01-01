from datetime import timedelta

import pytest
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.auto_matic import rules
from custom_components.auto_matic.rover import SURE

from .conftest import ROBOT

EYES = {"person": False}


@pytest.fixture
def eyes(hass):
    async def look(_call):
        return {"data": {"person": EYES["person"], "note": "A hallway"}}

    hass.services.async_register("ai_task", "generate_data", look, supports_response=SupportsResponse.ONLY)
    EYES["person"] = False


def at_night(hass):
    night = dt_util.now().replace(hour=2, minute=30, second=0, microsecond=0) + timedelta(days=1)
    async_fire_time_changed(hass, night + timedelta(milliseconds=600))


async def test_at_night_it_looks_and_says_nothing_when_all_is_well(hass, robot, setup, finish, eyes):
    rover = await setup(checks=["night"], ai_task="ai_task.eyes", night_at="")  # emptied: the usual time
    at_night(hass)
    await finish(rover)
    assert rover.run["what"] == "Night check" and rover.state == "done"
    assert [s.get("viewpoint") or s["room"] for s in robot.trips[0]] == ["Front door", "Kitchen", "Living room"]  # the spots first
    assert not rover.phones


async def test_a_person_at_night_is_always_reported(hass, robot, setup, finish, eyes):
    rover, EYES["person"] = await setup(checks=["night"], ai_task="ai_task.eyes"), True
    at_night(hass)
    await finish(rover)
    assert [c.data["title"] for c in rover.phones] == ["Person seen", "Night check"]


@pytest.mark.parametrize(
    ("answers", "sent", "told"),
    [
        ([True, False], False, []),  # the couch in the dark
        ([False, True, False], False, []),
        ([True, True], False, ["Person seen", "Night check"]),
        ([True, None], False, ["Person seen", "Night check"]),  # no second answer: better told for nothing
        ([True], True, ["Person seen", "Night check"]),  # an alarm went off meanwhile: one yes is enough
    ],
)
async def test_on_a_check_a_person_has_to_be_seen_twice(hass, robot, setup, finish, answers, sent, told):
    rover, left, asked = await setup(checks=["night"], ai_task="ai_task.eyes", spots=["Hall"], rooms=[]), iter(answers), []

    async def look(call):
        asked.append(call.data["instructions"])
        if sent:
            rover.run["sent"] = True
        if (said := next(left, False)) is None:
            raise HomeAssistantError("asleep")
        return {"data": {"person": said, "note": "Couch"}}

    hass.services.async_register("ai_task", "generate_data", look, supports_response=SupportsResponse.ONLY)
    at_night(hass)
    await finish(rover)
    assert [c.data["title"] for c in rover.phones] == told
    first = rover.run["photos"][0]
    assert first["person"] == bool(told) and first["note"].startswith("Probably nobody: Couch") == (not told)
    assert sum(q == SURE for q in asked) == (not sent)


async def test_it_can_also_tell_every_time(hass, robot, setup, finish, eyes):
    rover = await setup(checks=["night"], ai_task="ai_task.eyes", checks_tell="always")
    at_night(hass)
    await finish(rover)
    assert [c.data["title"] for c in rover.phones] == ["Night check"] and "Nobody recognised" in rover.phones[0].data["message"]


async def test_without_ai_and_without_photos_you_are_told(hass, robot, setup, finish):
    rover = await setup(checks=["night"])
    at_night(hass)
    await finish(rover)
    assert [c.data["title"] for c in rover.phones] == ["Night check"]
    assert rules.odd([], 0, looked=True) and not rules.odd([{"person": False, "moved": False}], 0, looked=True)
    assert rules.odd([{"person": False, "moved": False}], 1, looked=True)


@pytest.mark.parametrize("state", ["cleaning", "paused", "returning", "idle", "unavailable"])
async def test_not_when_the_robot_is_busy(hass, robot, setup, state):
    rover = await setup(checks=["night"])
    hass.states.async_set(ROBOT, state)
    at_night(hass)
    await hass.async_block_till_done()
    assert not rover.running and not robot.trips


async def test_nothing_by_itself_until_someone_chooses_it(hass, robot, setup):
    await setup(people=["person.a"])
    hass.states.async_set("person.a", "not_home")
    at_night(hass)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=9))
    await hass.async_block_till_done()
    assert not robot.trips


async def test_while_nobody_is_home(hass, robot, setup, finish, freezer):
    hass.states.async_set("person.a", "home")
    rover = await setup(checks=["away"], people=["person.a"], away_every=4)

    async def later(**time):
        freezer.tick(timedelta(**time))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    await later(hours=5)
    assert not robot.trips  # someone is home
    hass.states.async_set("person.a", "not_home")
    await later(hours=3)
    assert not robot.trips
    await later(hours=1, minutes=1)
    await finish(rover)
    assert len(robot.trips) == 1 and rover.run["what"] == "Check while you are out"
    await later(hours=1)
    assert len(robot.trips) == 1
    await later(hours=3, minutes=1)
    await finish(rover)
    assert len(robot.trips) == 2
    hass.states.async_set("person.a", "unavailable")  # a phone nobody can see counts as home
    await later(hours=9)
    assert len(robot.trips) == 2


async def test_it_goes_home_when_someone_comes_back(hass, robot, setup, monkeypatch):
    import asyncio

    hass.states.async_set("person.a", "not_home")
    rover, robot.hold = await setup(checks=["away"], people=["person.a"], away_every=1), asyncio.Event()
    start = dt_util.utcnow()
    for minutes in (1, 65):  # not with a frozen clock: the way home waits in real seconds
        now = start + timedelta(minutes=minutes)
        monkeypatch.setattr("custom_components.auto_matic.checks.dt_util", type("Clock", (), {"utcnow": lambda now=now: now}))
        async_fire_time_changed(hass, now)
        await asyncio.sleep(0.05)
    assert rover.running
    hass.states.async_set("person.a", "home")
    await hass.async_block_till_done()
    await asyncio.sleep(0.05)
    assert not rover.running and rover.state == "stopped" and robot.docks


async def test_the_robot_does_not_set_off_the_built_in_alarm(hass, robot, setup, finish):
    import asyncio

    panel = "alarm_control_panel.automatic_alarm"
    for sensor in ("binary_sensor.motion", "binary_sensor.door"):
        hass.states.async_set(sensor, "off")
    rover, robot.hold = await setup(alarm_mode="built_in", motion=["binary_sensor.motion"], doors=["binary_sensor.door"], exit_delay=0, entry_delay=0), asyncio.Event()
    await hass.services.async_call("alarm_control_panel", "alarm_arm_away", {"entity_id": panel}, blocking=True)
    rover.start("check", "Night check")
    await asyncio.sleep(0.02)
    hass.states.async_set("binary_sensor.motion", "on")
    await asyncio.sleep(0.02)
    assert hass.states.get(panel).state == "armed_away"
    hass.states.async_set("binary_sensor.door", "on")
    await asyncio.sleep(0.02)
    assert hass.states.get(panel).state == "triggered" and rover.run["sent"]
    robot.hold.set()
    await finish(rover)
