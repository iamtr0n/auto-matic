import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import Context, State, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed, async_mock_service, mock_restore_cache

from .conftest import ROBOT

SENSOR = "sensor.automatic_status"
ALARM = "alarm_control_panel.automatic_alarm"


def eyes(hass, robot):
    """An AI Task that sees the person the simulated robot met."""

    async def look(call):
        assert call.data["attachments"][0]["media_content_id"].startswith("media-source://auto_matic/")
        return {"data": {"person": len(robot.trips) == 2 and call.data["attachments"][0]["media_content_id"].endswith("/04.webp"), "note": "Someone stands there"}}

    hass.services.async_register("ai_task", "generate_data", look, supports_response=SupportsResponse.ONLY)


async def test_the_whole_protocol(hass, robot, setup, finish):
    rover, done, seen = await setup(ai_task="ai_task.eyes", clear_robot=True), async_capture_events(hass, "auto_matic_finished"), async_capture_events(hass, "auto_matic_person")
    eyes(hass, robot)
    robot.person_at = "Kitchen"
    await hass.services.async_call("auto_matic", "start", {"reason": "Kitchen window opened", "first": "kitchen"}, blocking=True)
    await finish(rover)
    assert robot.trips[0] == [{"viewpoint": "Kitchen"}, {"viewpoint": "Front door"}, {"room": "Living room"}]
    assert robot.trips[1][0] == {"viewpoint": "Kitchen", "look_around": 4}
    assert hass.states.get(SENSOR).state == "done" and hass.states.get(SENSOR).attributes["person"] == "Kitchen"
    photos = rover.run["photos"]
    assert len(photos) == 12 and photos[3]["person"] and photos[3]["moved"] and not photos[0]["moved"]
    assert seen[0].data["where"] == "Kitchen" and seen[0].data["by_robot"]
    assert done[0].data["summary"].startswith("Person seen: Kitchen.")
    titles = [c.data["title"] for c in rover.phones]
    assert titles == ["Kitchen window opened", "Person seen", "Kitchen window opened"]
    assert "authSig=" in rover.phones[1].data["data"]["image"] and "/mid/04.webp" in rover.phones[1].data["data"]["image"]


async def test_without_ai_it_still_says_what_changed(hass, robot, setup, finish):
    rover = await setup()
    robot.person_at = "Front door"
    await hass.services.async_call("auto_matic", "start", {}, blocking=True)
    await finish(rover)
    assert "Something changed between two photos: Front door" in rover.phones[-1].data["message"]
    assert not hass.services.has_service("ai_task", "generate_data")
    assert "did not check them for people" in rover.phones[0].data["message"]
    assert not any("Nobody recognised" in c.data["message"] for c in rover.phones)


async def test_buttons_and_a_missed_stop(hass, robot, setup, finish, hass_ws_client, hass_client):
    rover = await setup()
    robot.miss = "Front door"
    await hass.services.async_call("button", "press", {"entity_id": "button.automatic_quick_look"}, blocking=True)
    with pytest.raises(HomeAssistantError):
        rover.start("quick", "again")
    await finish(rover)
    assert len(robot.trips) == 1 and rover.run["missed"][0]["stop"] == "Front door"
    ws = await hass_ws_client()
    await ws.send_json_auto_id({"type": "auto_matic/runs"})
    run = (await ws.receive_json())["result"][0]
    web = await hass_client()
    for size, name, status in (("thumb", "01.webp", 200), ("full", "areas.jpg", 200), ("full", "run.json", 404), ("mid", "09.webp", 404)):
        assert (await web.get(f"/api/auto_matic/photo/{run['id']}/{size}/{name}")).status == status
    await hass.services.async_call("auto_matic", "judge", {"run": run["id"], "real": False}, blocking=True)
    await ws.send_json_auto_id({"type": "auto_matic/runs"})
    assert (await ws.receive_json())["result"][0]["judged"] == "false_alarm"


async def test_a_spot_where_it_gets_stuck_costs_an_alarm_no_minutes(hass, robot, setup, finish, monkeypatch):
    monkeypatch.setattr("custom_components.auto_matic.rover.STUCK_S", 0.05)
    rover, robot.stuck = await setup(rooms=[], spots=["Hall", "Back door", "Stairs"]), "Back door"
    async with asyncio.timeout(5):
        rover.start("protocol", "Back door opened", sent=True)
        await finish(rover)
    assert [[s["viewpoint"] for s in trip] for trip in robot.trips] == [["Back door", "Hall", "Stairs"], ["Hall", "Stairs"], ["Hall", "Stairs"]]
    assert rover.state == "done" and robot.refused == 0
    assert [m["stop"] for m in rover.run["missed"]] == ["Back door"] and "move that spot" in rover.run["missed"][0]["why"]
    assert {p["stop"] for p in rover.run["photos"]} == {"Hall", "Stairs"} and len(rover.run["photos"]) == 10


async def test_stuck_everywhere_still_ends(hass, robot, setup, finish, monkeypatch):
    monkeypatch.setattr("custom_components.auto_matic.rover.STUCK_S", 0.05)
    rover, robot.stuck = await setup(rooms=[], spots=["Hall"]), "Hall"
    async with asyncio.timeout(5):
        rover.start("patrol", "Patrol", minutes=5)
        await finish(rover)
    assert len(robot.trips) == 1 and len(rover.run["missed"]) == 1 and not rover.run["photos"] and robot.docks


async def test_photos_need_a_login(hass, robot, setup, finish, hass_client_no_auth):
    rover = await setup()
    rover.start("quick", "Quick look")
    await finish(rover)
    web = await hass_client_no_auth()
    assert (await web.get(f"/api/auto_matic/photo/{rover.run['id']}/thumb/01.webp")).status == 401


async def test_a_user_without_rights_sees_nothing(hass, robot, setup, finish, hass_ws_client, hass_read_only_access_token, hass_read_only_user):
    rover = await setup()
    rover.start("quick", "Quick look")
    await finish(rover)
    hass_read_only_user.groups = []
    hass_read_only_user.invalidate_cache()
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json_auto_id({"type": "auto_matic/runs"})
    assert not (await ws.receive_json())["success"]


async def test_it_says_why_it_could_not_go(hass, robot, setup, finish):
    rover = await setup(hazards=["binary_sensor.smoke"])
    robot.error = "The battery is too low"
    rover.start("protocol", "Test", sent=True)
    await finish(rover)
    assert rover.state == "failed" and "battery is too low" in rover.phones[-1].data["message"]
    hass.states.async_set("binary_sensor.smoke", "on")
    trips = len(robot.trips)
    rover.start("protocol", "Test", sent=True)
    await finish(rover)
    assert len(robot.trips) == trips and "stays on its dock" in rover.phones[-1].data["message"]


async def test_stop_sends_it_home(hass, robot, setup):
    rover, robot.hold = await setup(), asyncio.Event()
    rover.start("protocol", "Test")
    await asyncio.sleep(0)
    await hass.services.async_call("auto_matic", "stop", {}, blocking=True)
    assert rover.state == "stopped" and robot.docks[0].data["entity_id"] in (ROBOT, [ROBOT])


async def test_an_alarm_goes_before_a_patrol(hass, robot, setup, finish):
    rover, robot.hold = await setup(), asyncio.Event()
    rover.start("patrol", "Patrol", minutes=5)
    await asyncio.sleep(0)
    rover.start("protocol", "Alarm", sent=True)
    robot.hold.set()
    await finish(rover)
    assert rover.run["what"] == "Alarm" and rover.state == "done"
    robot.hold = asyncio.Event()
    rover.start("protocol", "Alarm", sent=True)
    with pytest.raises(HomeAssistantError):
        rover.start("protocol", "Second alarm", sent=True)
    await rover.stop()


async def test_existing_alarm(hass, robot, setup, finish):
    hass.states.async_set("alarm_control_panel.mine", "armed_away")
    rover = await setup(alarm_mode="existing", panel="alarm_control_panel.mine", person_alarm=True)
    ring = async_mock_service(hass, "alarm_control_panel", "alarm_trigger")
    hass.states.async_set("alarm_control_panel.mine", "triggered")
    await hass.async_block_till_done()
    assert rover.run["sent"]
    await finish(rover)
    # a person on another camera while armed: counts down, and says so when the alarm does not take it
    hass.states.async_set("alarm_control_panel.mine", "armed_away")
    with patch("custom_components.auto_matic.alert.COUNTDOWN_S", 0), patch("custom_components.auto_matic.rover.asyncio.sleep"):
        await hass.services.async_call("auto_matic", "person_seen", {"where": "Hall"}, blocking=True)
        await asyncio.gather(rover.alert._count, return_exceptions=True)
    assert len(ring) == 1 and rover.phones[-1].data["title"] == "ALARM FAILED"


async def test_false_alarm_button_stops_the_countdown(hass, robot, setup):
    hass.states.async_set("alarm_control_panel.mine", "armed_away")
    rover = await setup(alarm_mode="existing", panel="alarm_control_panel.mine", person_alarm=True, person_sensors=["binary_sensor.hall_person"])
    ring = async_mock_service(hass, "alarm_control_panel", "alarm_trigger")
    hass.states.async_set("binary_sensor.hall_person", "off")
    hass.states.async_set("binary_sensor.hall_person", "on", {"friendly_name": "Hall camera"})
    await asyncio.sleep(0.05)
    assert rover.alert.counting and "30 seconds" in rover.phones[-1].data["message"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AUTO_MATIC_FALSE_ALARM"})
    await asyncio.sleep(0.05)
    assert not rover.alert.counting and not ring and rover.phones[-1].data["title"] == "Alarm stopped"
    await rover.alert.person("Hall")
    assert not rover.alert.counting  # no second countdown
    rover.alert._told = float("-inf")
    await rover.alert.person("Kitchen")
    assert not rover.alert.counting and rover.phones[-1].data["message"] == "Kitchen."  # but still told


async def later(hass, seconds):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds + 1), fire_all=True)
    await asyncio.sleep(0.05)


async def arm(hass, how="alarm_arm_away"):
    await hass.services.async_call("alarm_control_panel", how, {"entity_id": ALARM}, blocking=True)


BUILT_IN = {"alarm_mode": "built_in", "doors": ["binary_sensor.door"], "motion": ["binary_sensor.motion"], "outputs": ["switch.siren"], "code": "1234"}


MINE = "alarm_control_panel.mine"


async def goes_off(hass, mode):
    """The alarm goes off and the robot is on its way."""
    if mode == "existing":
        hass.states.async_set(MINE, "armed_away")
        hass.states.async_set(MINE, "triggered")
    else:
        await hass.services.async_call("alarm_control_panel", "alarm_trigger", {"entity_id": ALARM}, blocking=True)
    await asyncio.sleep(0.02)


async def disarm(hass, mode):
    if mode == "existing":
        hass.states.async_set(MINE, "disarmed")
    else:
        await hass.services.async_call("alarm_control_panel", "alarm_disarm", {"entity_id": ALARM}, blocking=True)
    await asyncio.sleep(0.05)


async def test_built_in_alarm_from_door_to_robot(hass, robot, setup, finish):
    for sensor in ("door", "motion"):
        hass.states.async_set(f"binary_sensor.{sensor}", "off")
    hass.states.async_set("switch.siren", "off")
    on, off = async_mock_service(hass, "homeassistant", "turn_on"), async_mock_service(hass, "homeassistant", "turn_off")
    rover = await setup(**BUILT_IN)
    hass.states.async_set("binary_sensor.door", "on")
    assert hass.states.get(ALARM).state == "disarmed"
    hass.states.async_set("binary_sensor.door", "off")
    await arm(hass)
    assert hass.states.get(ALARM).state == "arming"
    await later(hass, 60)
    assert hass.states.get(ALARM).state == "armed_away"
    hass.states.async_set("binary_sensor.door", "unavailable")
    hass.states.async_set("binary_sensor.door", "off")
    await asyncio.sleep(0.01)
    assert hass.states.get(ALARM).state == "armed_away"  # back from unavailable and still closed
    hass.states.async_set("binary_sensor.door", "unavailable")
    hass.states.async_set("binary_sensor.door", "on", {"friendly_name": "Back door"})
    await asyncio.sleep(0.01)
    assert hass.states.get(ALARM).state == "pending" and not robot.trips
    await later(hass, 30)
    assert hass.states.get(ALARM).state == "triggered" and on and rover.run["what"] == "Back door opened"
    await finish(rover)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("alarm_control_panel", "alarm_disarm", {"entity_id": ALARM, "code": "0000"}, blocking=True)
    await hass.services.async_call("alarm_control_panel", "alarm_disarm", {"entity_id": ALARM, "code": "1234"}, blocking=True)
    assert hass.states.get(ALARM).state == "disarmed" and off[0].data["entity_id"] in ("switch.siren", ["switch.siren"])


async def test_motion_does_not_count_at_home_and_ringing_ends_by_itself(hass, robot, setup):
    hass.states.async_set("binary_sensor.motion", "off")
    rover = await setup(**{**BUILT_IN, "outputs": []})
    await arm(hass, "alarm_arm_home")
    hass.states.async_set("binary_sensor.motion", "on")
    await asyncio.sleep(0.01)
    assert hass.states.get(ALARM).state == "armed_home"
    await hass.services.async_call("alarm_control_panel", "alarm_trigger", {"entity_id": ALARM}, blocking=True)
    assert hass.states.get(ALARM).state == "triggered"
    await later(hass, 300)
    assert hass.states.get(ALARM).state == "armed_home"
    await rover.stop()


async def test_home_and_away(hass, robot, setup):
    for who in ("a", "b"):
        hass.states.async_set(f"person.{who}", "home")
    await setup(alarm_mode="built_in", people=["person.a", "person.b"], auto_arm=True)
    hass.states.async_set("person.a", "not_home")
    hass.states.async_set("person.b", "unavailable")
    await later(hass, 120)
    assert hass.states.get(ALARM).state == "disarmed"  # an unknown phone counts as home
    hass.states.async_set("person.b", "not_home")
    await asyncio.sleep(0.01)
    await later(hass, 120)
    assert hass.states.get(ALARM).state == "armed_away"
    hass.states.async_set("person.a", "home")
    await asyncio.sleep(0.05)
    assert hass.states.get(ALARM).state == "disarmed"


async def test_person_seen_by_a_user_call_is_not_a_trigger(hass, robot, setup, finish, hass_admin_user):
    rover = await setup()
    await hass.services.async_call("auto_matic", "start", {}, blocking=True, context=Context(user_id=hass_admin_user.id))
    assert rover.run["sent"] is False
    await finish(rover)


async def ring(hass):
    await hass.services.async_call("alarm_control_panel", "alarm_trigger", {"entity_id": ALARM}, blocking=True)


async def test_a_siren_left_on_by_a_restart_is_switched_off(hass, robot, setup):
    mock_restore_cache(hass, [State(ALARM, "triggered", {"armed_as": "armed_away", "after_ringing": "armed_away", "switched_on": ["switch.siren"]})])
    off = async_mock_service(hass, "homeassistant", "turn_off")
    await setup(**BUILT_IN)
    assert [c.data["entity_id"] for c in off] == [["switch.siren"]] or off[0].data["entity_id"] == "switch.siren"
    assert hass.states.get(ALARM).state == "armed_away" and hass.states.get(ALARM).attributes["switched_on"] == []


async def test_saving_the_options_while_it_rings_stops_the_siren(hass, robot, setup):
    hass.states.async_set("switch.siren", "off")
    async_mock_service(hass, "homeassistant", "turn_on")
    off = async_mock_service(hass, "homeassistant", "turn_off")
    rover = await setup(**BUILT_IN)
    await ring(hass)
    hass.config_entries.async_update_entry(rover.entry, options={"alarm_mode": "none"})
    await hass.async_block_till_done()
    assert off


async def test_a_siren_that_starts_after_the_disarm_is_switched_off_again(hass, robot, setup):
    hass.states.async_set("switch.siren", "off")
    slow, log = asyncio.Event(), []

    async def turn_on(call):
        await slow.wait()
        log.append("on")

    async def turn_off(call):
        log.append("off")

    await setup(**BUILT_IN)
    hass.services.async_register("homeassistant", "turn_on", turn_on)
    hass.services.async_register("homeassistant", "turn_off", turn_off)
    ringing = hass.async_create_task(ring(hass))
    await asyncio.sleep(0.05)
    await hass.services.async_call("alarm_control_panel", "alarm_disarm", {"entity_id": ALARM, "code": "1234"}, blocking=True)
    slow.set()
    await ringing
    assert log[-2:] == ["on", "off"]


async def test_a_dead_siren_is_reported_and_does_not_hold_up_the_other(hass, robot, setup):
    hass.states.async_set("switch.good", "off")
    hass.states.async_set("switch.dead", "unavailable")
    on = async_mock_service(hass, "homeassistant", "turn_on")
    rover = await setup(**{**BUILT_IN, "outputs": ["switch.dead", "switch.good"]})
    await ring(hass)
    assert len(on) == 2
    assert any("switch.dead" in c.data["message"] and "switch.good" not in c.data["message"] for c in rover.phones)


async def test_panic_while_disarmed_ends_disarmed(hass, robot, setup):
    rover = await setup(**{**BUILT_IN, "outputs": []})
    await ring(hass)
    await rover.stop()
    await later(hass, 300)
    assert hass.states.get(ALARM).state == "disarmed"


async def test_arming_is_no_way_around_the_code(hass, robot, setup):
    rover = await setup(**{**BUILT_IN, "outputs": []})
    await arm(hass, "alarm_arm_home")
    with pytest.raises(HomeAssistantError):
        await arm(hass)  # the exit delay would open the house for a minute
    await ring(hass)
    for how in ("alarm_arm_home", "alarm_arm_away"):
        with pytest.raises(HomeAssistantError):
            await arm(hass, how)
    assert hass.states.get(ALARM).state == "triggered"
    await rover.stop()


async def test_the_entry_delay_survives_a_restart(hass, robot, setup):
    mock_restore_cache(hass, [State(ALARM, "pending", {"armed_as": "armed_away"})])
    rover = await setup(**{**BUILT_IN, "outputs": []})
    assert hass.states.get(ALARM).state == "pending"
    await later(hass, 30)
    assert hass.states.get(ALARM).state == "triggered"
    await rover.stop()


async def test_disarmed_from_outside_stays_disarmed(hass, robot, setup):
    hass.states.async_set("person.a", "home")
    await setup(alarm_mode="built_in", people=["person.a"], auto_arm=True)
    hass.states.async_set("person.a", "not_home")
    await asyncio.sleep(0.01)
    await later(hass, 120)
    assert hass.states.get(ALARM).state == "armed_away"
    await hass.services.async_call("alarm_control_panel", "alarm_disarm", {"entity_id": ALARM}, blocking=True)
    hass.states.async_set("person.a", "not_home", {"latitude": 1})
    hass.states.async_set("person.a", "Work")
    await asyncio.sleep(0.01)
    await later(hass, 120)
    assert hass.states.get(ALARM).state == "disarmed"


async def test_a_late_false_alarm_says_that_it_is_too_late(hass, robot, setup):
    rover = await setup(**{**BUILT_IN, "outputs": []})
    await ring(hass)
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AUTO_MATIC_FALSE_ALARM"})
    await asyncio.sleep(0.05)
    assert any("Disarm it" in c.data["message"] for c in rover.phones) and hass.states.get(ALARM).state == "triggered"
    await rover.stop()


async def test_a_hanging_ai_does_not_hold_the_run(hass, robot, setup, finish):
    rover, calls = await setup(ai_task="ai_task.eyes"), []

    async def hang(call):
        calls.append(call)
        await asyncio.Event().wait()

    hass.services.async_register("ai_task", "generate_data", hang, supports_response=SupportsResponse.ONLY)
    with patch("custom_components.auto_matic.rover.AI_S", 0.01):
        rover.start("protocol", "Test", sent=True)
        await finish(rover)
    assert rover.state == "done" and len(calls) == 2 and "were not checked" in rover.phones[-1].data["message"]


async def test_an_ai_that_is_slow_now_and_then_keeps_looking(hass, robot, setup, finish):
    rover, calls = await setup(ai_task="ai_task.eyes", spots=["A", "B", "C", "D", "E", "F"], rooms=[]), []

    async def sometimes(call):
        calls.append(call)
        if len(calls) % 3 == 1:
            await asyncio.Event().wait()
        return {"data": {"person": False, "note": "Empty"}}

    hass.services.async_register("ai_task", "generate_data", sometimes, supports_response=SupportsResponse.ONLY)
    with patch("custom_components.auto_matic.rover.AI_S", 0.05):
        rover.start("quick", "Test")
        await finish(rover)
    unchecked = [p for p in rover.run["photos"] if p["note"] == "Not checked"]
    assert len(unchecked) == len(rover.run["photos"]) // 2 > 2


async def test_an_unexpected_error_reaches_the_phone(hass, robot, setup, finish):
    rover = await setup()
    with patch("custom_components.auto_matic.rover.store.sheet", side_effect=ValueError):
        rover.start("protocol", "Test", sent=True)
        await finish(rover)
    assert rover.state == "failed" and "could not finish" in rover.phones[-1].data["message"]


async def test_actions_need_the_right_to_control(hass, robot, setup, hass_read_only_user):
    await setup()
    for action, data in (("start", {}), ("stop", {}), ("person_seen", {"where": "Hall"})):
        with pytest.raises(Unauthorized):
            await hass.services.async_call("auto_matic", action, data, blocking=True, context=Context(user_id=hass_read_only_user.id))
    assert not robot.trips


async def test_alert_buttons_need_the_right_to_control(hass, robot, setup, hass_read_only_user, hass_admin_user):
    hass.states.async_set("alarm_control_panel.mine", "armed_away")
    rover = await setup(alarm_mode="existing", panel="alarm_control_panel.mine", person_alarm=True)
    ring = async_mock_service(hass, "alarm_control_panel", "alarm_trigger")
    await rover.alert.person("Hall")
    for button in ("AUTO_MATIC_FALSE_ALARM", "AUTO_MATIC_SOUND_ALARM"):
        hass.bus.async_fire("mobile_app_notification_action", {"action": button}, context=Context(user_id=hass_read_only_user.id))
    await asyncio.sleep(0.05)
    assert rover.alert.counting and not ring
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AUTO_MATIC_FALSE_ALARM"}, context=Context(user_id=hass_admin_user.id))
    await asyncio.sleep(0.05)
    assert not rover.alert.counting


async def test_your_own_automation_may_report_a_person_without_an_alarm(hass, robot, setup):
    rover = await setup()
    await hass.services.async_call("auto_matic", "person_seen", {"where": "Hall"}, blocking=True)
    assert rover.phones[-1].data["title"] == "Person seen"


async def test_a_disarm_while_the_alarm_starts_is_not_a_failure(hass, robot, setup):
    hass.states.async_set("alarm_control_panel.mine", "armed_away")
    rover = await setup(alarm_mode="existing", panel="alarm_control_panel.mine", person_alarm=True)
    async_mock_service(hass, "alarm_control_panel", "alarm_trigger")
    ringing = hass.async_create_task(rover.alert.ring())
    await asyncio.sleep(0.05)
    hass.states.async_set("alarm_control_panel.mine", "disarmed")
    await ringing
    assert not any(c.data["title"] == "ALARM FAILED" for c in rover.phones)


@pytest.mark.parametrize("people", [{"a": "home", "b": "not_home"}, {"a": "not_home", "b": "unavailable"}, {}])
@pytest.mark.parametrize("mode", ["existing", "built_in"])
async def test_a_disarm_sends_it_home_when_someone_is_home_or_may_be(hass, robot, setup, people, mode):
    for who, where in people.items():
        hass.states.async_set(f"person.{who}", where)
    rover = await setup(alarm_mode=mode, panel=MINE, people=[f"person.{who}" for who in people])
    await goes_off(hass, mode)
    await disarm(hass, mode)
    assert not rover.running and rover.state == "stopped" and robot.docks


@pytest.mark.parametrize("mode", ["existing", "built_in"])
async def test_a_disarm_with_nobody_home_lets_it_finish(hass, robot, setup, finish, mode):
    hass.states.async_set("person.a", "not_home")
    rover = await setup(alarm_mode=mode, panel=MINE, people=["person.a"])
    await goes_off(hass, mode)
    await disarm(hass, mode)
    assert rover.running and any("finishes its round" in c.data["message"] for c in rover.phones)
    await finish(rover)
    assert rover.state == "done" and rover.run["photos"]


@pytest.mark.parametrize("mode", ["existing", "built_in"])
async def test_someone_who_gets_home_after_that_disarm_ends_it(hass, robot, setup, mode):
    hass.states.async_set("person.a", "not_home")
    rover = await setup(alarm_mode=mode, panel=MINE, people=["person.a"])
    await goes_off(hass, mode)
    hass.states.async_set("person.a", "home")
    await asyncio.sleep(0.02)
    assert rover.running  # it still rings: coming home alone changes nothing
    hass.states.async_set("person.a", "Work")
    await disarm(hass, mode)
    assert rover.running
    hass.states.async_set("person.a", "home")
    await asyncio.sleep(0.05)
    assert not rover.running and rover.state == "stopped"


async def test_an_administrator_lets_it_save_spots_and_an_alarm_only_uses_them(hass, robot, setup, finish, hass_admin_user, hass_read_only_user):
    rover = await setup(spots=[], rooms=["Kitchen", "Den"], room_spots=True, clear_robot=True)

    async def look(user=None):
        robot.trips.clear()
        rover.start("quick", "Quick look", by=Context(user_id=user and user.id))
        await finish(rover)
        assert rover.state == "done" and {p["stop"] for p in rover.run["photos"]} == {"Kitchen", "Den"}
        return [[(s.get("viewpoint") or s["room"], s.get("look_around", 1)) for s in trip] for trip in robot.trips]

    once, all_round = [("Kitchen", 1), ("Den", 1)], [("AutoMatic Kitchen", 3), ("AutoMatic Den", 3)]
    assert await look() == [once] and await look(hass_read_only_user) == [once] and not robot.spots
    assert await look(hass_admin_user) == [once, all_round]
    assert robot.saved == [("AutoMatic Kitchen", hass_admin_user.id), ("AutoMatic Den", hass_admin_user.id)]
    assert await look() == [all_round]
    robot.map = "map 2"  # a new map: the robot refuses the old spots
    assert await look() == [all_round, once] and await look() == [once]
    assert await look(hass_admin_user) == [once, all_round] and await look() == [all_round]


async def test_switched_off_it_saves_no_spots_and_deletes_nothing(hass, robot, setup, finish, hass_admin_user):
    rover = await setup(clear_robot=False, spots=[], rooms=["Kitchen"])
    rover.start("quick", "Quick look", by=Context(user_id=hass_admin_user.id))
    await finish(rover)
    assert rover.state == "done" and not robot.saved and len(robot.roll) == 1


async def test_the_button_passes_on_who_pressed_it(hass, robot, setup, finish, hass_admin_user):
    rover = await setup(spots=[], rooms=["Kitchen"], room_spots=True)
    button = next(s.entity_id for s in hass.states.async_all("button") if "quick" in s.entity_id)
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True, context=Context(user_id=hass_admin_user.id))
    await finish(rover)
    assert robot.saved == [("AutoMatic Kitchen", hass_admin_user.id)] and len(rover.run["photos"]) == 4


async def test_a_trip_that_fails_for_another_reason_keeps_the_spots(hass, robot, setup, finish):
    rover = await setup(spots=[], rooms=["Kitchen"])
    rover.looks, robot.error = {"kitchen": "AutoMatic Kitchen"}, "Battery is low"
    rover.start("quick", "Quick look")
    await finish(rover)
    assert rover.state == "failed" and rover._known() == {"kitchen": "AutoMatic Kitchen"}


async def test_right_after_a_restart_it_waits_for_the_map(hass, robot, setup, finish, monkeypatch):
    monkeypatch.setattr("custom_components.auto_matic.rover.MAP_RETRY_S", 0)
    rover = await setup()
    robot.no_map = ["raised", "answered"]
    rover.start("quick", "Quick look")
    await finish(rover)
    assert rover.state == "done" and len(robot.trips) == 3 and rover.run["photos"]
    monkeypatch.setattr("custom_components.auto_matic.rover.MAP_WAIT_S", 0)
    robot.no_map = ["answered"]
    rover.start("quick", "Quick look")
    await finish(rover)
    assert rover.state == "failed" and "map has not loaded" in rover.run["error"] and len(robot.trips) == 4


async def test_a_robot_that_someone_parked_does_not_have_to_dock_first(hass, robot, setup, finish, monkeypatch):
    monkeypatch.setattr("custom_components.auto_matic.rover.PARKED_S", 0.02)
    rover = await setup()
    rover.start("quick", "Test")
    await finish(rover)
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_set(ROBOT, "idle")
    before = len(robot.trips)
    async with asyncio.timeout(3):
        rover.start("quick", "Test")
        await finish(rover)
    assert rover.state == "done" and len(robot.trips) > before


async def test_the_next_trip_waits_until_the_robot_is_docked(hass, robot, setup, finish, monkeypatch, hass_admin_user):
    rover = await setup(spots=[], rooms=["Kitchen", "Den"], room_spots=True)
    robot.drive_s = 0.05
    rover.start("quick", "Quick look", by=Context(user_id=hass_admin_user.id))
    await finish(rover)
    assert rover.state == "done" and len(rover.run["photos"]) == 8 and robot.refused == 0
    robot.drive_s = 1  # so that it is still on its way at the last step, also on a slow computer
    await rover.find_pet()  # pressed while it still drives home
    await finish(rover)
    assert rover.state == "done" and robot.refused == 0
    monkeypatch.setattr("custom_components.auto_matic.rover.DOCK_WAIT_S", 0)
    rover.start("quick", "Quick look")
    await finish(rover)
    assert rover.state == "failed" and rover.run["error"] == "The robot is busy"  # it never came home: that integration's own words


async def test_a_clean_is_not_waited_for(hass, robot, setup, finish):
    rover = await setup()
    hass.states.async_set("vacuum.robot", "cleaning")
    rover.start("quick", "Quick look")
    await finish(rover)
    assert rover.state == "failed" and robot.refused == 1 and not robot.trips


async def test_the_robot_never_fills_up_with_its_photos(hass, robot, setup, finish):
    rover = await setup(clear_robot=True)
    robot.roll = {f"theirs {n}" for n in range(6)}
    for _ in range(3):
        rover.start("quick", "Quick look")
        await finish(rover)
        assert rover.state == "done" and not rover.run["missed"]
    assert len(robot.photos) > 10 and robot.roll == {f"theirs {n}" for n in range(6)}


async def test_a_full_robot_says_so(hass, robot, setup, finish):
    rover = await setup()
    robot.roll = {f"theirs {n}" for n in range(10)}
    rover.start("quick", "Quick look")
    await finish(rover)
    assert rover.state == "failed" and "delete some in the Matic app" in rover.phones[-1].data["message"] and len(robot.roll) == 10


async def test_a_photo_that_stayed_on_the_robot_goes_with_the_next(hass, robot, setup, finish):
    rover, robot.can_free = await setup(spots=["Hall"], rooms=[], clear_robot=True), False
    rover.start("quick", "Quick look")
    await finish(rover)
    assert robot.roll
    robot.can_free = True
    rover.start("quick", "Quick look")
    await finish(rover)
    assert not robot.roll and not rover._spent


async def test_a_no_is_asked_twice_and_a_yes_once(hass, robot, setup, finish):
    rover, answers = await setup(spots=["Hall"], rooms=[], ai_task="ai_task.eyes"), iter([False, True, True, False, False])

    async def look(_call):
        return {"data": {"person": next(answers), "note": "x"}}

    hass.services.async_register("ai_task", "generate_data", look, supports_response=SupportsResponse.ONLY)
    rover.start("quick", "Quick look")
    await finish(rover)
    assert [p["person"] for p in rover.run["photos"]] == [True, True, False] and next(answers, None) is None
