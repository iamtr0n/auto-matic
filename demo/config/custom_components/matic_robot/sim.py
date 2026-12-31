"""The pretend robot and its pretend home: a floor plan, furniture and something that drives. Same names inside as the real integration, only what AutoMatic looks at."""

import asyncio
import math
import struct
from collections import deque
from types import SimpleNamespace as Bag

from homeassistant.util import dt as dt_util

ROOMS = {
    "Living room": [(0, 0), (5.2, 0), (5.2, 4.2), (0, 4.2)],
    "Kitchen": [(3.4, 4.2), (5.2, 4.2), (5.2, 2.9), (9.4, 2.9), (9.4, 6.4), (3.4, 6.4)],
    "Hallway": [(5.2, 1.4), (9.4, 1.4), (9.4, 2.9), (5.2, 2.9)],
    "Office": [(5.2, -2.2), (9.4, -2.2), (9.4, 1.4), (5.2, 1.4)],
}
ZONES = {"stairs": [(8.3, 1.5), (9.3, 1.5), (9.3, 2.8), (8.3, 2.8)], "no_go": [(5.4, -2.1), (6.3, -2.1), (6.3, -1.3), (5.4, -1.3)]}
DOORS = [(5.1, 1.7, 5.3, 2.6), (6.3, 2.8, 7.2, 3.0), (7.2, 1.3, 8.0, 1.5), (3.9, 4.1, 4.8, 4.3)]
FURNITURE = [  # x, y, x, y in metres
    (0.7, 3.2, 3.0, 4.0), (0.7, 2.5, 1.2, 3.3), (1.0, 0.08, 2.9, 0.42), (4.6, 3.6, 5.05, 4.05), (1.75, 1.75, 1.83, 1.83), (2.75, 1.75, 2.83, 1.83), (1.75, 2.25, 1.83, 2.33), (2.75, 2.25, 2.83, 2.33),
    (3.5, 5.75, 8.6, 6.32), (8.75, 3.6, 9.32, 6.32), (5.6, 4.45, 7.4, 5.15), (6.8, -2.1, 8.6, -1.45), (8.95, -0.9, 9.32, 1.2), (7.5, -1.2, 7.9, -0.8), (5.4, 2.62, 6.1, 2.82),
]
DOCK, MISSION, STEP = (0.45, 1.4, 0.0), 1, 0.05
WALLS = [(*a, *b) for r in ROOMS.values() for a, b in zip(r, r[1:] + r[:1], strict=True)]


def within(box, x, y, room=0.0):
    return box[0] - room <= x <= box[2] + room and box[1] - room <= y <= box[3] + room


def contains(ring, x, y):
    hit = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1], strict=True):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


def full(x, y, room=0.0):
    """A wall or something that stands there."""
    if any(within(d, x, y) for d in DOORS):
        return False
    wall = any(within((min(a, c), min(b, d), max(a, c), max(b, d)), x, y, 0.045 + room) for a, b, c, d in WALLS)
    return wall or any(within(f, x, y, room) for f in FURNITURE)


FREE = {(i, j) for i in range(-2, 97) for j in range(-24, 67) if any(contains(r, i / 10, j / 10) for r in ROOMS.values()) and not full(i / 10, j / 10, 0.16) and not within((8.1, 1.4, 9.4, 2.9), i / 10, j / 10)}
FREE |= {(i, j) for i in range(100) for j in range(-24, 67) if any(within(d, i / 10, j / 10, 0.12) for d in DOORS)}


def way(start, end):
    """The shortest way around the furniture."""
    first, last = (min(FREE, key=lambda c: math.hypot(c[0] / 10 - p[0], c[1] / 10 - p[1])) for p in (start, end))
    came, queue = {first: None}, deque([first])
    while queue and last not in came:
        x, y = queue.popleft()
        for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1), (x + 1, y + 1), (x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1)):
            if cell in FREE and cell not in came:
                came[cell] = (x, y)
                queue.append(cell)
    path, cell = [], last
    while cell is not None:
        path.append((cell[0] / 10, cell[1] / 10))
        cell = came.get(cell)
    return path[::-1]


class Sim:
    """Drives, turns and takes photos. Stands in for runtime_data of the real integration."""

    def __init__(self):
        self.op = Bag(paused=False, cleaning=False, returning=False, is_charging=True, battery_percentage=87)
        self.pose = Bag(x=DOCK[0], y=DOCK[1], heading=DOCK[2])
        rooms = tuple(Bag(id=f"room_{i}", name=n, boundary=tuple(b)) for i, (n, b) in enumerate(ROOMS.items(), 1))
        zones = tuple(Bag(mission_id=MISSION, kind=k, outline=tuple(b)) for k, b in ZONES.items())
        self.zones, self.moving, self.said, self.number, self.changed = zones, None, 0.0, 0, lambda _state: None
        self.photos, self.viewpoints, self.client = Bag(latest=None, async_clear_from_robot=self.async_clear_from_robot), Bag(all=()), self
        self.session = Bag(client=self, floor=Bag(value=Bag(mission_id=MISSION, rooms=rooms)), poses=Bag(value={MISSION: self.pose}), state=Bag(value=Bag(operational=self.op)))
        self._connection = self

    def room(self, x, y):
        return next((r for r in self.session.floor.value.rooms if contains(list(r.boundary), x, y)), None)

    async def async_clear_from_robot(self, *_):
        return True

    # the joystick
    async def _async_send_channel_payload(self, _channel, payload):
        speed, linear, angular = payload[4:], 0.0, 0.0
        while speed:
            value = struct.unpack("<f", speed[1:5])[0]
            linear, angular, speed = (value, angular, speed[5:]) if speed[0] == 0x0D else (linear, value, speed[5:])
        if not (linear or angular):
            return
        self.leave()
        p = self.pose
        p.heading = math.remainder(p.heading + angular * 0.1, math.tau)
        x, y = p.x + linear * 0.1 * math.cos(p.heading), p.y + linear * 0.1 * math.sin(p.heading)
        if not full(x, y, 0.12):
            p.x, p.y = x, y

    def leave(self):
        if self.moving:
            self.moving.cancel()
            self.moving = None
        self.op.is_charging = self.op.returning = False
        self.changed("idle")

    def go(self, x, y, then=None):
        self.leave()

        async def drive():
            path, p = [*way((self.pose.x, self.pose.y), (x, y))[1:], (x, y)], self.pose
            for i, (tx, ty) in enumerate(path):
                ahead = path[min(i + 3, len(path) - 1)]
                while (left := math.hypot(tx - p.x, ty - p.y)) > 0.01:
                    want = math.atan2(ahead[1] - p.y, ahead[0] - p.x) if math.hypot(ahead[0] - p.x, ahead[1] - p.y) > 0.02 else p.heading
                    p.heading = math.remainder(p.heading + max(-0.35, min(0.35, math.remainder(want - p.heading, math.tau))), math.tau)
                    share = min(1, STEP / left)
                    p.x, p.y = p.x + (tx - p.x) * share, p.y + (ty - p.y) * share
                    await asyncio.sleep(0.05)
            if then:
                then()

        self.moving = asyncio.create_task(drive())

    def home(self):
        if self.op.is_charging:
            return self.changed("docked")

        def there():
            self.pose.heading, self.op.returning, self.op.is_charging = DOCK[2], False, True
            self.changed("docked")

        self.go(DOCK[0], DOCK[1], there)
        self.op.returning = True
        self.changed("returning")

    async def snap(self):
        await asyncio.sleep(0.6)
        self.number += 1
        room = self.room(self.pose.x, self.pose.y)
        name = room.name.lower().replace(" ", "_") if room else "hallway"
        if name == "living_room":
            name = f"look_{round(math.degrees(self.pose.heading) / 45) % 8}"
        self.photos.latest = Bag(photo_id=f"{self.number}-{name}", captured_at=dt_util.utcnow())

    # the map
    async def async_watch(self, _collection, got):
        for px in range(-1, 21):
            for py in range(-6, 15):
                await got(Bag(value=(px, py)))
        await asyncio.Event().wait()
