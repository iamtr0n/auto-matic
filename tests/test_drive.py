"""Driving by hand, with the pretend robot of the demo home: it really moves, turns and takes photos, only faster."""

import asyncio
import importlib.util
import math
from pathlib import Path

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from custom_components.auto_matic import drive as by_hand
from custom_components.auto_matic.const import DRIVE
from custom_components.auto_matic.link import coarse, speed_bytes

spec = importlib.util.spec_from_file_location("demo_sim", Path(__file__).parents[1] / "demo/config/custom_components/matic_robot/sim.py")
sim_file = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim_file)


class Link:
    """What link.py reads from the Matic integration, straight from the pretend robot."""

    def __init__(self, sim):
        self.sim, self.robot, self.sent, self.snaps, self.blind, self.off = sim, "vacuum.robot", [], 0, False, False

    def __call__(self, *_):
        return self

    def floor(self):
        return self.sim.session.floor.value

    def pose(self):
        p = self.sim.pose
        return sim_file.Bag(x=p.x, y=p.y, heading=p.heading)

    def doing(self):
        op = self.sim.op
        return "cleaning" if op.cleaning else "returning" if op.returning else "docked" if op.is_charging else "out"

    def battery(self):
        return self.sim.op.battery_percentage

    def room_at(self, x, y):
        return self.sim.room(x, y)

    def keep_out(self, x, y):
        return any(sim_file.contains(list(z.outline), x, y) for z in self.sim.zones)

    def map_key(self):
        return "a" * 64

    def plan(self):
        return {"rooms": [], "zones": [], "spots": [{"name": s.name, "x": s.x, "y": s.y, "h": 0} for s in self.sim.viewpoints.all]}

    async def marks(self, page):
        page(0, 0, bytes([1, 1] + [0] * 254))
        page(1, 1, bytes([0] * 255 + [1]))
        await asyncio.Event().wait()

    async def speed(self, linear, angular):
        if self.off:
            raise OSError("gone")
        self.sent.append((linear, angular))
        await self.sim._async_send_channel_payload("user_command", speed_bytes(linear, angular))

    async def snap(self):
        self.snaps += 1
        if not self.blind:
            self.sim.number += 1
            self.sim.photos.latest = sim_file.Bag(photo_id=str(self.sim.number))

    def photo(self):
        latest = self.sim.photos.latest
        return latest and {"id": latest.photo_id, "at": "2026-01-01T00:00:00+00:00", "url": f"/api/matic_robot/photo/E/{latest.photo_id}"}


@pytest.fixture
async def hand(hass, setup, monkeypatch, hass_admin_user):
    for name, seconds in {"STILL_S": 0.02, "SETTLE_S": 0.02, "EVERY_S": 0.005, "TICK_S": 0.005, "PHOTO_S": 0.4, "AGAIN_S": 0.1, "LOST_S": 0.1, "GAP_S": 0.05, "HOLD_S": 0.15, "STUCK_S": 0.3}.items():
        monkeypatch.setattr(by_hand, name, seconds)
    link = Link(sim_file.Sim())
    monkeypatch.setattr(by_hand, "Link", link)
    rover = await setup()
    drive = hass.data[DRIVE]
    drive.test, drive.sim, drive.who, drive.run = link, link.sim, Context(user_id=hass_admin_user.id), rover
    yield drive
    await drive.let_go()
    for task in (drive._telling, drive._marking, drive.sim.moving):
        if task:
            task.cancel()
    await hass.async_block_till_done()


async def until(true, seconds=5):
    async with asyncio.timeout(seconds):
        while not true():
            await asyncio.sleep(0.01)


async def test_the_stick_drives_and_a_lost_phone_stops_it(hand):
    await hand.joystick(1, 0)
    await until(lambda: hand.sim.pose.x > 0.5)
    await until(lambda: hand._stick.done())  # nobody let go: no word is enough
    assert hand.test.sent[-3:] == [(0, 0)] * 3
    await until(lambda: hand.state == "ready")
    assert hand.test.photo() and max(v for v, _ in hand.test.sent) == by_hand.FORWARD


async def test_the_stick_stops_before_stairs_and_outside_the_map(hand):
    hand.sim.pose.x, hand.sim.pose.y, hand.sim.pose.heading = 8.15, 2.1, 0.0  # just before the stairs
    await hand.joystick(1, 0)
    await until(lambda: hand.blocked)
    assert not any(v for v, _ in hand.test.sent)
    await hand.joystick(-1, 0)  # back is fine
    await until(lambda: any(v < 0 for v, _ in hand.test.sent))


async def test_the_stick_slows_down_and_stops_in_front_of_furniture(hand):
    pose, cell = hand.sim.pose, 0.03
    pose.x, pose.y, pose.heading = 1.5, 1.2, 0.0
    wall = bytearray(256)
    wall[0::16] = b"\x01" * 16  # the first column of a page: a wall at x = 1.92
    hand._cells = {(4, y): bytes(wall) for y in range(1, 4)}
    assert hand._ahead() == pytest.approx(1.92 - 1.5 - 0.17, abs=cell)
    for _ in range(400):
        await hand.joystick(1, 0)
        await asyncio.sleep(0.01)
        if hand.blocked:
            break
    assert hand.blocked == "close" and pose.x + 0.17 < 1.92
    assert {round(v, 3) for v, _ in hand.test.sent if v} == {0.1}
    await hand.joystick(1, 1)  # turning away is fine
    await until(lambda: hand.test.sent[-1] == (0.0, 1.0))
    pose.heading = math.pi
    assert hand._ahead() == math.inf


async def test_it_does_not_trust_a_position_that_no_longer_changes(hand, monkeypatch):
    hand.sim.op.is_charging = False
    hand.sim.pose.x, hand.sim.pose.y = 2.3, 1.2
    monkeypatch.setattr(hand.test, "pose", lambda: sim_file.Bag(x=2.3, y=1.2, heading=0.0))
    monkeypatch.setattr(by_hand, "BLIND_M", 0.1)
    for _ in range(100):
        await hand.joystick(1, 0)
        await asyncio.sleep(0.01)
        if hand.blocked:
            break
    assert hand.blocked == "stuck" and hand.test.sent[-1][0] == 0


async def test_it_counts_what_it_drove_while_its_position_stands_still(hand, monkeypatch):
    """As on a real robot that leaves its dock: 74 centimetres before the position moved."""
    monkeypatch.setattr(hand.test, "pose", lambda: sim_file.Bag(x=1.5, y=1.2, heading=0.0))
    wall = bytearray(256)
    wall[0::16] = b"\x01" * 16
    hand._cells = {(4, y): bytes(wall) for y in range(1, 4)}  # 25 cm in front of it
    for _ in range(600):
        await hand.joystick(1, 0)
        await asyncio.sleep(0.01)
        if hand.blocked:
            break
    assert hand.blocked == "close" and hand._ahead(0.2) == pytest.approx(0.05, abs=0.031)


async def test_stop_holds_while_somebody_else_still_pushes(hand):
    await hand.joystick(1, 0)
    await until(lambda: hand.test.sent)
    await hand.stop(hand.who)
    count = len(hand.test.sent)
    for _ in range(30):
        await hand.joystick(1, 0)
        await asyncio.sleep(0.01)
    assert len(hand.test.sent) == count
    await hand.joystick(0, 0)
    await hand.joystick(1, 0)
    await until(lambda: len(hand.test.sent) > count)


async def test_looking_around_ends_when_nobody_watches(hand):
    hand.sim.op.is_charging = False
    gone = hand.listen(lambda _news: None)
    await hand.look()
    await until(lambda: hand.around)
    gone()
    await until(lambda: hand.state != "look")
    assert hand.state == "error" and len(hand.around["shots"]) < 8


async def test_no_photos_when_they_are_off(hand, monkeypatch):
    monkeypatch.setattr("custom_components.auto_matic.matic.photos_off", lambda *_: True)
    await hand.joystick(1, 0)
    await until(lambda: hand._stick.done())
    await hand.snap()
    await until(lambda: hand.state == "error")
    assert not hand.test.snaps and "off" in hand.error


async def test_a_lost_connection_ends_the_stick_and_says_so(hand):
    hand.test.off = True
    await hand.joystick(1, 0)
    await until(lambda: hand.state == "error")
    assert hand._speed == (0.0, 0.0)


@pytest.mark.parametrize(("change", "why"), [({"cleaning": True}, "cleaning"), ({"battery_percentage": 9}, "battery")])
async def test_when_nobody_may_drive(hand, change, why):
    vars(hand.sim.op).update(change)
    for job in (hand.joystick(1, 0), hand.go(1, 1, hand.who), hand.snap(), hand.look(), hand.set_follow(True)):
        with pytest.raises(HomeAssistantError, match=why):
            await job
    assert not hand.test.sent and not hand.test.snaps


async def test_a_round_goes_first(hass, hand, robot):
    """Someone drives and follows. The alarm goes off: their driving ends, and nobody can take the robot back until the round is done."""
    hand.listen(lambda _news: None)
    await hand.set_follow(True)
    await hand.joystick(1, 0)
    robot.hold = asyncio.Event()
    hand.run.start("protocol", "Front door opened", sent=True)
    await until(lambda: robot.trips)
    assert not hand.follow and hand._stick.done() and hand._following.done()
    with pytest.raises(HomeAssistantError, match="round"):
        await hand.joystick(1, 0)
    with pytest.raises(HomeAssistantError, match="round"):
        await hand.save("Door", {"x": 1, "y": 1, "heading": 0}, "always", hand.who)
    robot.hold.set()
    await hand.home()  # Send home also ends the round
    assert not hand.run.running


async def test_a_tap_uses_the_official_action_as_the_person_who_tapped(hass, hand):
    calls = []

    async def spot(call):
        calls.append(call)
        hand.sim.leave()
        hand.sim.pose.x = call.data["x"]

    hass.services.async_register("matic_robot", "go_to_spot", spot)
    with pytest.raises(HomeAssistantError, match="outside"):
        await hand.go(50, 50, hand.who)
    await hand.go(2.0, 1.4, hand.who)
    assert calls[0].context is hand.who and calls[0].data["room"] == "room_1"
    await hand.stop(hand.who)  # on its way: its new goal is where it is
    assert calls[1].data["x"] == hand.sim.pose.x and hand.state == "ready"


async def test_follow_ends_with_the_last_page(hand):
    gone = hand.listen(lambda _news: None)
    await hand.set_follow(True)
    await until(lambda: hand.test.snaps > 2)
    gone()
    await until(lambda: hand._following.done())
    assert not hand.follow


async def test_no_photo_is_asked_for_twice_and_then_said(hand):
    hand.test.blind = True
    await hand.snap()
    await until(lambda: hand.state == "error")
    assert hand.test.snaps == 2 and "No photo" in hand.error


async def test_all_around(hass, hand):
    with pytest.raises(HomeAssistantError, match="dock"):
        await hand.look()
    hand.sim.op.is_charging = False
    gone = hand.listen(lambda _news: None)
    await hand.look()
    await until(lambda: hand.state != "look", 20)
    turns = [round(shot["h"] / 45) % 8 for shot in hand.around["shots"]]
    assert hand.state == "ready" and turns == list(range(8)) and all(abs(math.remainder(s["h"] - 45 * i, 360)) < 9 for i, s in enumerate(hand.around["shots"]))
    gone()


async def test_what_a_page_hears(hass, hand):
    heard = []
    gone = hand.listen(heard.append)
    await until(lambda: any(m.get("marks") for m in heard))
    assert {"at", "state", "plan", "marks"} <= {k for m in heard for k in m}
    marks = next(m["marks"] for m in heard if m.get("marks"))
    assert (marks["w"], marks["h"], marks["cell"]) == (32, 32, 0.03) and marks["bits"].startswith("Aw")  # the first two cells
    count = len(heard)
    await asyncio.sleep(0.3)
    assert len(heard) == count  # nothing changed, nothing sent
    gone()


async def test_spots_saved_moved_and_deleted_on_the_map(hass, hand, robot, monkeypatch):
    robot_spots = hand.sim.viewpoints

    async def save(call):
        if call.data["x"] > 50:
            raise HomeAssistantError("outside every room")
        robot_spots.all = (*robot_spots.all, sim_file.Bag(name=call.data["name"], x=call.data["x"], y=call.data["y"], heading=math.radians(call.data["heading"])))

    async def forget(call):
        robot_spots.all = tuple(s for s in robot_spots.all if s.name != call.data["viewpoint"])

    hass.services.async_register("matic_robot", "save_photo_viewpoint", save)
    hass.services.async_register("matic_robot", "delete_photo_viewpoint", forget)
    monkeypatch.setattr("custom_components.auto_matic.matic.entry_of", lambda *_: sim_file.Bag(options={}, runtime_data=sim_file.Bag(viewpoints=robot_spots)))
    entry, names = hand.run.entry, lambda: [s.name for s in robot_spots.all]
    await hand.save("Couch", {"x": 2, "y": 2, "heading": 90}, "pet", hand.who)
    await hass.async_block_till_done()
    assert names() == ["Couch", "Couch · 2", "Couch · 3"] == entry.options["pet_spots"]
    with pytest.raises(HomeAssistantError, match="outside"):
        await hand.save("Couch", {"x": 99, "y": 2, "heading": 90}, "pet", hand.who)
    assert sorted(names()) == ["Couch", "Couch · 2", "Couch · 3"] and {s.x for s in robot_spots.all} == {2}  # the old one is back
    await hand.save("Couch", {"x": 3, "y": 2, "heading": 0}, "always", hand.who)  # another place and another use
    await hass.async_block_till_done()
    assert names() == ["Couch"] and entry.options["spots"] == ["Front door", "Kitchen", "Couch"] and entry.options["pet_spots"] == []
    await hand.forget("Couch", hand.who)
    await hass.async_block_till_done()
    assert not names() and entry.options["spots"] == ["Front door", "Kitchen"]
    for bad in ("  ", "AutoMatic Hall", "Couch · 2"):
        with pytest.raises(HomeAssistantError, match="another name"):
            await hand.save(bad, {"x": 2, "y": 2, "heading": 0}, "always", hand.who)


async def test_try_a_spot(hand, robot, finish):
    await hand.try_spot("Front door", hand.who)
    await finish(hand.run)
    assert robot.trips == [[{"viewpoint": "Front door"}]] and hand.run.state == "done" and not hand.run.phones
    robot.miss = "Kitchen"
    await hand.try_spot("Kitchen", hand.who)
    await finish(hand.run)
    assert hand.run.state == "failed" and hand.run.run["error"] == "It could not get there"


async def test_only_administrators(hass, hand, hass_ws_client, hass_read_only_access_token, hass_admin_user):
    assert hass_admin_user.is_admin
    guest = await hass_ws_client(hass, hass_read_only_access_token)
    fields = {"joystick": {"forward": 1, "turn": 0}, "go": {"x": 1, "y": 1}, "follow": {"on": True}, "save": {"name": "A", "x": 1, "y": 1, "heading": 0, "use": "always"}, "forget": {"name": "A"}, "try": {"name": "A"}}
    for name in ("", *(f"/{action}" for action in by_hand.ACTIONS)):
        await guest.send_json_auto_id({"type": f"auto_matic/drive{name}", **fields.get(name[1:], {})})
        assert (await guest.receive_json())["error"]["code"] == "unauthorized", name
    boss = await hass_ws_client(hass)
    await boss.send_json_auto_id({"type": "auto_matic/drive/joystick", "forward": 5, "turn": 0})
    assert (await boss.receive_json())["error"]["code"] == "invalid_format"
    await boss.send_json_auto_id({"type": "auto_matic/drive/look"})
    assert "dock" in (await boss.receive_json())["error"]["message"]
    assert not hand.test.sent


def test_bytes_and_cells():
    assert speed_bytes(0, 0) == b"\x12\x02\x12\x00" and len(speed_bytes(0.25, 1)) == 14
    page = bytearray(1024)
    page[33] = 3  # second row, second column
    assert coarse(bytes(page))[:2] == b"\x01\x00" and sum(coarse(bytes(page))) == 1
