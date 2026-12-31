"""A made-up home: a simulated robot that follows the contract of matic_robot.run_photo_tour, and drawn photos."""

import io
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.core import SupportsResponse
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


# The official action's stop: a room, or a saved spot with 1 to 4 photos around it.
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
        self.photos: dict[str, bytes] = {}
        self.docks = async_mock_service(hass, "vacuum", "return_to_base")
        hass.services.async_register("matic_robot", "run_photo_tour", self.trip, TRIP, supports_response=SupportsResponse.OPTIONAL)
        hass.states.async_set(ROBOT, "docked")

    async def trip(self, call):
        self.trips.append(call.data["stops"])
        answer = {"entity_id": ROBOT, "photos": [], "missed": []}
        if self.error:
            return {"robots": [answer | {"error": {"reason": "photo_tour_low_battery", "message": self.error}}]}
        for stop in call.data["stops"]:
            if self.hold:
                await self.hold.wait()
            name = stop.get("viewpoint") or stop["room"]
            if name == self.miss:
                answer["missed"].append({**stop, "reason": "photo_tour_no_arrival", "message": "It could not get there"})
                continue
            for turn in range(stop.get("look_around", 1)):
                number = f"p{len(self.photos)}"
                url = f"/api/matic_robot/photo/E/{number}"
                self.photos[url] = picture(person=name == self.person_at and len(self.trips) == 2 and turn == 0)
                if self.pet_at == (name, turn):
                    self.pets.add(number)
                where = {"viewpoint": name, "room": "Hall", "heading": 90.0 * turn} if "viewpoint" in stop else {"room": name}
                photo = {**where, "photo_id": number, "captured_at": datetime.now(UTC).isoformat(), "url": url}
                answer["photos"].append(photo)
                self.hass.bus.async_fire("matic_robot_photo_taken", {"entity_id": ROBOT, **photo})
        return {"robots": [answer]}


@pytest.fixture
async def robot(hass):
    return Robot(hass)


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
