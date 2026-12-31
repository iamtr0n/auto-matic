"""A made-up home: a simulated robot that follows the contract of matic_robot.run_photo_tour, and drawn photos."""

import asyncio
import io
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.setup import async_setup_component
from PIL import Image, ImageDraw, ImageEnhance
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

import custom_components.auto_matic  # noqa: F401 - so that one test file can also run alone

ROBOT = "vacuum.robot"


@pytest.fixture(scope="session")
def mock_bluetooth_adapters():
    """The test kit prepares Bluetooth for everyone. Nothing here uses it."""


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Load custom_components from this repository."""


def picture(person: bool = False, light: float = 1) -> bytes:
    image = Image.new("RGB", (680, 560), (90, 90, 110))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 330, 680, 560), fill=(140, 100, 70))
    draw.rectangle((60, 120, 190, 330), fill=(60, 60, 70))
    if person:
        draw.rectangle((330, 60, 430, 420), fill=(225, 215, 200))
    image = ImageEnhance.Brightness(image).enhance(light)
    out = io.BytesIO()
    image.save(out, "WEBP")
    return out.getvalue()


# The official action's stop: a room, or a saved spot with 1 to 4 photos around it. Exact positions are for administrators only, so AutoMatic does not use them.
STOP = vol.Any(
    vol.Schema({vol.Required("viewpoint"): str, vol.Optional("look_around"): vol.All(int, vol.Range(1, 4))}),
    vol.Schema({vol.Required("room"): str}),
)
TRIP = vol.Schema({
    vol.Required("entity_id"): str, vol.Required("stops"): vol.All([STOP], vol.Length(1, 12)),
    vol.Required("full_resolution"): bool, vol.Required("report_failures"): bool, vol.Required("skip_cooldown"): bool,
})


class Robot:
    def __init__(self, hass) -> None:
        self.hass, self.trips, self.person_at, self.miss, self.error, self.hold = hass, [], None, None, None, None
        self.pet_at = None  # (spot, turn)
        self.pets: set[str] = set()
        self.at, self.map = None, "map 1"
        self.photos: dict[str, bytes] = {}
        self.roll: set[str] = set()  # photos on the robot: it holds ten and then takes no more
        self.can_free, self.refused = True, 0
        self.stuck = None  # a stop where it stands still without a photo
        self.saved, self.refuse, self.no_map = [], None, []  # no_map: how each next trip says that the map is not loaded
        hass.services.async_register("matic_robot", "save_photo_viewpoint", self.save, vol.Schema({vol.Required("entity_id"): str, vol.Required("name"): str, **{vol.Optional(k): vol.Coerce(float) for k in ("x", "y", "heading")}}))
        hass.services.async_register("matic_robot", "delete_photo_viewpoint", self.forget, vol.Schema({vol.Required("entity_id"): str, vol.Required("viewpoint"): str}))
        self.spots: dict[str, tuple] = {}  # saved in a test: name -> room and map
        self.docks, self.drive_s = [], 0.01  # how long the way home takes
        hass.services.async_register("vacuum", "return_to_base", self.dock)
        hass.services.async_register("matic_robot", "run_photo_tour", self.trip, TRIP, supports_response=SupportsResponse.OPTIONAL)
        hass.states.async_set(ROBOT, "docked")

    async def free(self, _hass, _robot, photos):
        if self.can_free:
            self.roll -= photos
        return self.can_free

    async def _admin(self, call):
        """The real one checks this first: nobody, or somebody without rights, may not change its spots."""
        user = await self.hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        if user is None or not user.is_admin:
            raise Unauthorized(context=call.context)

    async def forget(self, call):
        await self._admin(call)
        del self.spots[call.data["viewpoint"]]

    async def save(self, call):
        await self._admin(call)
        if call.data["name"] in self.spots:
            raise HomeAssistantError("taken", translation_domain="matic_robot", translation_key="viewpoint_name_taken")
        if self.refuse:
            raise HomeAssistantError(self.refuse)
        self.saved.append((call.data["name"], call.context.user_id))
        self.spots[call.data["name"]] = (self.at, self.map)

    async def dock(self, call):
        self.docks.append(call)
        self.go_home()

    def go_home(self):
        """The real one is only sent on its way: it reports docked a while later."""
        if self.hass.states.get(ROBOT).state != "docked":
            self.hass.states.async_set(ROBOT, "returning")
            self.hass.async_create_background_task(self.drive_home(), "drive home")

    async def drive_home(self):
        await asyncio.sleep(self.drive_s)
        self.hass.states.async_set(ROBOT, "docked")

    async def trip(self, call):
        """The real one takes no trip while it cleans or drives home, and drives home after every trip."""
        if self.hass.states.get(ROBOT).state in ("cleaning", "paused", "returning"):
            self.refused += 1
            return {"robots": [{"entity_id": ROBOT, "photos": [], "missed": [], "error": {"reason": "photo_tour_robot_busy", "message": "The robot is busy"}}]}
        answer = await self.visit(call)
        self.go_home()
        return answer

    async def visit(self, call):
        self.trips.append(call.data["stops"])
        answer = {"entity_id": ROBOT, "photos": [], "missed": []}
        if self.no_map:
            if self.no_map.pop(0) == "raised":
                raise HomeAssistantError("photo_tour_rooms_unavailable", translation_domain="matic_robot", translation_key="photo_tour_rooms_unavailable")
            return {"robots": [answer | {"error": {"reason": "photo_tour_rooms_unavailable", "message": "No map"}}]}
        if self.error:
            return {"robots": [answer | {"error": {"reason": "photo_tour_low_battery", "message": self.error}}]}
        for name in (stop.get("viewpoint", "") for stop in call.data["stops"]):
            if name.startswith("AutoMatic ") and self.spots.get(name, (0, 0))[1] != self.map:
                raise HomeAssistantError("viewpoint_other_floor", translation_domain="matic_robot", translation_key="viewpoint_other_floor")
        self.hass.states.async_set(ROBOT, "idle")
        for stop in call.data["stops"]:
            if self.hold:
                await self.hold.wait()
            name = stop.get("viewpoint") or stop["room"]
            self.at = name
            if name == self.stuck:
                await asyncio.sleep(180)
            if name == self.miss:
                answer["missed"].append({**stop, "reason": "photo_tour_no_arrival", "message": "It could not get there"})
                continue
            for turn in range(stop.get("look_around", 1)):
                if len(self.roll) >= 10:
                    answer["missed"].append({**stop, "reason": "photo_tour_no_photo", "message": "No photo"})
                    break
                number = f"p{len(self.photos)}"
                self.roll.add(number)
                url = f"/api/matic_robot/photo/E/{number}"
                self.photos[url] = picture(person=name == self.person_at and len(self.trips) == 2 and turn == 0)
                if self.pet_at == (name, turn):
                    self.pets.add(number)
                where = {"viewpoint": name, "room": "Hall", "heading": 90.0 * turn} if "viewpoint" in stop else {"room": name}
                photo = {**where, "photo_id": number, "captured_at": datetime.now(UTC).isoformat(), "url": url}
                answer["photos"].append(photo)
                self.hass.bus.async_fire("matic_robot_photo_taken", {"entity_id": ROBOT, **photo})
                await asyncio.sleep(0)
        return {"robots": [answer]}


@pytest.fixture
async def robot(hass, monkeypatch):
    robot = Robot(hass)
    monkeypatch.setattr("custom_components.auto_matic.matic.async_free", robot.free)
    monkeypatch.setattr("custom_components.auto_matic.rover.DOCK_POLL_S", 0.005)
    return robot


@pytest.fixture
def setup(hass, robot, tmp_path):
    """Set AutoMatic up with these options. Photos come from the simulated robot, files go to a temporary folder."""

    async def _setup(**options):
        assert await async_setup_component(hass, "http", {})
        hass.config.config_dir = str(tmp_path)
        phones = async_mock_service(hass, "notify", "mobile_app_test")
        entry = MockConfigEntry(domain="auto_matic", data={"robot": ROBOT, "spots": ["Front door", "Kitchen"], "rooms": ["Living room"], "phones": ["mobile_app_test"], **options})
        entry.add_to_hass(hass)
        with patch("homeassistant.components.frontend.async_setup", return_value=True), patch("custom_components.auto_matic.add_extra_js_url"):
            assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        rover = entry.runtime_data

        async def fetch(url):
            return robot.photos[url]

        rover._fetch = fetch
        rover.phones = phones
        return rover

    return _setup


@pytest.fixture
def finish():
    """Wait for the end of a run."""

    async def _finish(rover):
        import asyncio

        await asyncio.gather(rover._task, return_exceptions=True)
        await rover.hass.async_block_till_done()

    return _finish
