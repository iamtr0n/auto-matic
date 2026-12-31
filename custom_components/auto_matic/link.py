"""The look inside the Matic integration that driving by hand needs, all in one file.

That integration has public actions for trips and photo spots, and AutoMatic uses those wherever they exist. There is none for the
position, the floor plan, the furniture on the map or a joystick. It opens no connection of its own: everything goes through the one
that integration already has, with its login, its no-go zones and its no-photo rooms.

shortcut: none of this is promised to stay. When an update of that integration changes it, driving says so and everything else goes on.
"""

from __future__ import annotations

import logging
import struct
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import matic
from .const import MATIC

_LOGGER = logging.getLogger(__name__)
OBSTACLE, LOW = 3, 5  # what a map cell holds: furniture and walls, or something low
SIDE, CELL = 32, 0.015  # cells in one page of the map, metres in one cell
COARSE = 2  # cells joined into one for the screen
POINTS = 160  # of one room's outline


def speed_bytes(linear: float, angular: float) -> bytes:
    """m/s forward, rad/s to the left. The bytes were published by Burgess-Software/unofficial-matic-sdk (MIT). Zeros are left out, as the app does."""
    speed = b"".join(tag + struct.pack("<f", v) for tag, v in ((b"\x0d", linear), (b"\x15", angular)) if v)
    body = b"\x12" + bytes([len(speed)]) + speed
    return b"\x12" + bytes([len(body)]) + body


def coarse(occupancy: bytes) -> bytes:
    """One page of the map, four cells joined into one: 1 where something stands."""
    n = SIDE // COARSE
    return bytes(
        any(occupancy[(y * COARSE + j) * SIDE + x * COARSE + i] in (OBSTACLE, LOW) for j in range(COARSE) for i in range(COARSE))
        for y in range(n) for x in range(n)
    )


def thin(points: Any) -> list[list[float]]:
    step = max(1, -(-len(points) // POINTS))
    return [[round(p[0], 2), round(p[1], 2)] for p in points[::step]]


class Link:
    """One robot, through the Matic integration."""

    def __init__(self, hass: HomeAssistant, robot: str) -> None:
        self.hass, self.robot = hass, robot

    @property
    def entry(self) -> Any:
        entry = matic.entry_of(self.hass, self.robot)
        if entry is None or getattr(entry, "runtime_data", None) is None:
            raise HomeAssistantError("The robot is not connected")
        return entry

    @property
    def session(self) -> Any:
        return self.entry.runtime_data.session

    def floor(self) -> Any:
        return self.session.floor.value

    def pose(self) -> Any:
        floor = self.floor()
        return self.session.poses.value.get(floor.mission_id) if floor else None

    def doing(self) -> str:
        op = self.session.state.value.operational
        return "paused" if op.paused else "cleaning" if op.cleaning else "returning" if op.returning else "docked" if op.is_charging else "out"

    def battery(self) -> int | None:
        return self.session.state.value.operational.battery_percentage

    # ── the map ──
    def room_at(self, x: float, y: float) -> Any:
        from custom_components.matic_robot.client.zones import room_at

        floor = self.floor()
        return room_at(floor, (x, y)) if floor else None

    def keep_out(self, x: float, y: float) -> bool:
        """A no-go zone or stairs. Also yes while the zones cannot be read."""
        from custom_components.matic_robot.viewpoints import near_no_go_zone, readable_zones

        floor, zones = self.floor(), readable_zones(self.entry)
        return floor is None or zones is None or near_no_go_zone(zones, floor.mission_id, (x, y))

    def map_key(self) -> str | None:
        from custom_components.matic_robot.slam_view_data import map_session_key

        return map_session_key(self.entry.runtime_data)

    def plan(self) -> dict[str, Any]:
        """Rooms, zones and photo spots of the floor it is on. Metres; degrees counter-clockwise."""
        from math import degrees

        from custom_components.matic_robot.viewpoints import readable_zones

        floor = self.floor()
        if floor is None:
            return {"rooms": [], "zones": [], "spots": []}
        here = floor.mission_id
        spots = [s for s in self.entry.runtime_data.viewpoints.all if s.mission_id == here]
        return {
            "rooms": [{"name": r.name, "b": thin(r.boundary)} for r in floor.rooms],
            "zones": [{"kind": z.kind, "b": thin(z.outline)} for z in readable_zones(self.entry) or () if z.mission_id == here and z.kind in ("no_go", "stairs")],
            "spots": [{"name": s.name, "x": round(s.x, 2), "y": round(s.y, 2), "h": round(degrees(s.heading))} for s in spots],
        }

    async def marks(self, page: Callable[[int, int, bytes], None]) -> None:
        """Furniture and walls as the robot sees them: first the whole floor, then what changes. Runs until cancelled."""
        from custom_components.matic_robot.client.slam_tiles import decode_slam_structure_tile

        def read(entry: Any) -> tuple[Any, bytes]:
            tile = decode_slam_structure_tile(entry)
            return tile, coarse(tile.occupancy)

        async def got(entry: Any) -> None:
            floor = self.floor()
            if entry.value and floor:
                tile, cells = await self.hass.async_add_executor_job(read, entry)
                if tile.mission_id == floor.mission_id:
                    page(tile.page_x, tile.page_y, cells)

        await self.session.client.async_watch("map_integrated", got)

    # ── moving and photos ──
    async def speed(self, linear: float, angular: float) -> None:
        await self.session.client._connection._async_send_channel_payload("user_command", speed_bytes(linear, angular))

    async def visit(self, name: str) -> Any:
        """Go to a saved photo spot and face its way. That integration keeps a paused clean meanwhile."""
        from custom_components.matic_robot.robot_controls import RobotControls

        floor = self.floor()
        spot = next((s for s in self.entry.runtime_data.viewpoints.all if floor and s.mission_id == floor.mission_id and matic.key(s.name) == matic.key(name)), None)
        if spot is None:
            raise HomeAssistantError(f"{name} is not on this map")
        if self.keep_out(spot.x, spot.y):
            raise HomeAssistantError(f"{name} is in or next to a no-go zone or stairs")
        await RobotControls(self.hass, self.entry, self.robot).async_go_to_viewpoint(spot)
        return spot

    async def snap(self) -> None:
        """That integration refuses this in a no-photo room."""
        from custom_components.matic_robot.robot_controls import RobotControls

        await RobotControls(self.hass, self.entry, self.robot).async_take_photo()

    def photo(self) -> dict[str, str] | None:
        """The newest one that Home Assistant has."""
        photo = self.entry.runtime_data.photos.latest
        return {"id": photo.photo_id, "at": photo.captured_at.isoformat(), "url": f"/api/{MATIC}/photo/{self.entry.entry_id}/{photo.photo_id}"} if photo else None
