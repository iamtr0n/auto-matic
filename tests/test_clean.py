"""Something happens while the robot cleans. The pretend robot of the demo home really drives, only faster."""

import asyncio
import math

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.auto_matic import clean as clean_file
from custom_components.auto_matic import drive as by_hand
from custom_components.auto_matic.const import DRIVE

from .conftest import ROBOT, picture
from .test_drive import Link, sim_file

SPOTS = {"Front door": (3.0, 1.2, 0.0, "room_1"), "Stairs": (7.8, 2.1, 0.0, "room_3")}


class Cleaner(Link):
    """Keeps a paused clean while it is sent somewhere, like the real one."""

    def __init__(self, sim, hass):
        super().__init__(sim)
        self.hass, self.visited, self.stubborn = hass, [], False
        sim.viewpoints.all = tuple(sim_file.Bag(name=n, x=x, y=y, heading=h, room_id=r) for n, (x, y, h, r) in SPOTS.items())

    def set(self, *, cleaning, paused):
        self.sim.op.cleaning, self.sim.op.paused, self.sim.op.is_charging = cleaning, paused, False
        self.hass.states.async_set(ROBOT, "paused" if paused else "cleaning" if cleaning else "idle")

    def doing(self):
        return "paused" if self.sim.op.paused else super().doing()

    async def visit(self, name):
        spot = next(s for s in self.sim.viewpoints.all if s.name == name)
        self.visited.append(name)
        self.glide(spot.x, spot.y, spot.heading)
        return spot

    def glide(self, x, y, heading=None):
        """There in a tenth of a second. The way around the furniture is tested with the driving."""
        self.sim.leave()
        self.set(cleaning=True, paused=False)  # seen on a real robot: while it drives to a spot it says it is cleaning
        pose = self.sim.pose

        async def drive():
            dx, dy = (x - pose.x) / 5, (y - pose.y) / 5
            for _ in range(5):
                pose.x, pose.y = pose.x + dx, pose.y + dy
                await asyncio.sleep(0.02)
            pose.heading = pose.heading if heading is None else heading
            await asyncio.sleep(0.05)  # and it says "paused" a moment after it arrived
            self.set(cleaning=True, paused=True)

        self.sim.moving = asyncio.create_task(drive())


@pytest.fixture
async def home(hass, robot, setup, monkeypatch):
    for name, seconds in {"STILL_S": 0.02, "SETTLE_S": 0.02, "EVERY_S": 0.005, "PHOTO_S": 0.4, "AGAIN_S": 0.1, "LOST_S": 0.1, "GAP_S": 0.02, "STUCK_S": 0.3, "ARRIVE_EVERY_S": 0.04}.items():
        monkeypatch.setattr(by_hand, name, seconds)
    for name, seconds in {"PAUSE_S": 0.2, "RESUME_S": 0.2, "ROLL_S": 0.01, "POLL_S": 0.01, "CONNECT_S": 1}.items():
        monkeypatch.setattr(clean_file, name, seconds)
    link = Cleaner(sim_file.Sim(), hass)
    link.sim.pose.x, link.sim.pose.y = 2.2, 1.2
    monkeypatch.setattr(by_hand, "Link", link)
    rover = await setup(spots=list(SPOTS), rooms=[])

    async def fetch(_url):
        return picture()

    async def pause(_call):
        if not link.stubborn:
            link.set(cleaning=True, paused=True)

    async def command(call):
        assert call.data["command"] == "resume"
        link.set(cleaning=True, paused=False)

    async def to_spot(call):
        link.glide(call.data["x"], call.data["y"])

    rover._fetch, rover.link, rover.sim, rover.commands = fetch, link, link.sim, []
    hass.services.async_register("vacuum", "pause", pause)
    hass.services.async_register("vacuum", "send_command", command)
    hass.services.async_register("matic_robot", "go_to_spot", to_spot)
    link.set(cleaning=True, paused=False)
    yield rover
    await hass.data[DRIVE].let_go()
    if link.sim.moving:
        link.sim.moving.cancel()


async def test_an_alarm_pauses_the_clean_and_it_goes_on_afterwards(hass, home, robot, finish):
    home.start("protocol", "Front door opened", sent=True)
    await finish(home)
    assert home.state == "done" and not robot.trips and not robot.docks  # no official trip: that one refuses a robot that cleans
    assert home.link.visited[:2] == ["Front door", "Stairs"] and not home.run["missed"]
    by_spot = {name: [p for p in home.run["photos"] if p["stop"] == name] for name in SPOTS}
    assert all(len(photos) == 5 for photos in by_spot.values())  # one quick, four all round
    assert home.link.doing() == "cleaning" and home.clean.held is None
    assert math.hypot(home.sim.pose.x - 2.2, home.sim.pose.y - 1.2) < 0.2  # back where it stopped
    assert "Its clean waits." in home.phones[0].data["message"]


async def test_a_round_someone_asks_for_does_not_interrupt_a_clean(hass, home, finish):
    home.start("quick", "Quick look")
    await finish(home)
    assert home.state == "failed" and home.link.doing() == "cleaning" and not home.link.visited


async def test_a_clean_that_was_already_paused_stays_paused(home, finish):
    home.link.set(cleaning=True, paused=True)
    home.start("protocol", "Door", sent=True)
    await finish(home)
    assert home.run["photos"] and home.link.doing() == "paused" and home.clean.held is None


async def test_disarming_lets_the_clean_go_on_and_send_home_ends_it(hass, home, robot, finish):
    home.start("protocol", "Door", sent=True)
    await asyncio.sleep(0.3)
    await home.stop()
    assert home.state == "stopped" and home.link.doing() == "cleaning" and not robot.docks
    home.start("protocol", "Door", sent=True)
    await asyncio.sleep(0.3)
    assert home.clean.held
    await home.stop(home=True)
    assert robot.docks and home.clean.held is None


async def test_a_real_alarm_takes_over_the_waiting_clean(home, finish):
    home.start("protocol", "Started by hand")
    await asyncio.sleep(0.3)
    home.start("protocol", "Front door opened", sent=True)
    await finish(home)
    assert home.run["what"] == "Front door opened" and home.state == "done"
    assert home.link.doing() == "cleaning" and home.clean.held is None


async def test_a_second_alarm_on_the_way_back(home, finish):
    home.start("protocol", "One", sent=False)
    async with asyncio.timeout(20):
        while home.state != "done":
            await asyncio.sleep(0.01)
    assert home.running and home.clean.held
    home.start("protocol", "Two", sent=True)
    await finish(home)
    assert home.run["what"] == "Two" and home.run["photos"] and home.link.doing() == "cleaning"


async def test_it_says_so_when_the_clean_cannot_be_paused_or_finished(hass, home, robot, finish):
    home.link.stubborn = True
    home.start("protocol", "Door", sent=True)
    await finish(home)
    assert "did not pause its clean" in home.run["error"] and home.clean.held is None and home.link.doing() == "cleaning"
    home.link.stubborn = False
    async_mock_service(hass, "vacuum", "send_command")  # takes it and does nothing
    home.start("protocol", "Door", sent=True)
    await finish(home)
    assert robot.docks and home.phones[-1].data["title"] == "Clean not finished" and home.clean.held is None


async def test_low_battery_and_no_photos_leave_the_clean_alone(home, finish, monkeypatch):
    home.sim.op.battery_percentage = 10
    home.start("protocol", "Door", sent=True)
    await finish(home)
    assert "battery" in home.run["error"] and home.link.doing() == "cleaning"
    home.sim.op.battery_percentage = 80
    monkeypatch.setattr("custom_components.auto_matic.matic.photos_off", lambda *_: True)
    home.start("protocol", "Door", sent=True)
    await finish(home)
    assert "Photos are off" in home.run["error"] and home.link.doing() == "cleaning"


async def test_someone_sends_the_robot_home_during_the_round(hass, home, finish):
    home.start("protocol", "Door", sent=True)
    await asyncio.sleep(0.3)
    home.sim.moving.cancel()
    home.link.set(cleaning=False, paused=False)
    home.sim.op.returning = True
    await finish(home)
    assert "sent home" in home.run["error"] and home.clean.held is None and len(home.link.visited) <= 2
    assert all(p.data["title"] != "Clean not finished" for p in home.phones)


async def test_a_waiting_clean_survives_a_restart(home):
    home.link.set(cleaning=True, paused=True)
    await home.clean._keep({"resume": True, "x": 2.2, "y": 1.2})
    home.clean.held = None
    await home.clean.load()
    await home.clean.after_restart()
    assert home.link.doing() == "cleaning" and home.clean.held is None
    sent = async_mock_service(home.hass, "vacuum", "send_command")  # someone let it go on already: leave it alone
    await home.clean._keep({"resume": True, "x": 7.0, "y": 1.2})
    await home.clean.after_restart()
    assert not sent and home.clean.held is None and home.sim.pose.x < 3


async def test_a_spot_it_cannot_reach_is_missed_and_the_next_one_is_not(home, finish, monkeypatch):
    real = home.link.visit

    async def visit(name):
        if name == "Front door":
            raise HomeAssistantError("Front door is not on this map")
        return await real(name)

    monkeypatch.setattr(home.link, "visit", visit)
    home.start("protocol", "Door", sent=True)
    await finish(home)
    assert [m["stop"] for m in home.run["missed"]] == ["Front door"] and {p["stop"] for p in home.run["photos"]} == {"Stairs"}
