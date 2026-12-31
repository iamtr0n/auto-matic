"""Driving by hand: a joystick, a tap on the map, photo after photo, and a view all around.

Only for administrators, over the open page and never from an automation. There is no video: the robot sends photos, and none while it moves.
A watchdog run always goes first: it takes the robot over, and nobody can drive until it is done.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import math
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from . import matic
from .const import ASIDE, CONF_CLEAR, CONF_PET_SPOTS, CONF_ROBOT, CONF_SPOTS, DEFAULTS, DOMAIN, MATIC, MINE, USE_ALWAYS, USE_PET
from .link import CELL, COARSE, SIDE, Link

_LOGGER = logging.getLogger(__name__)
MIN_BATTERY = 15
IDLE_HOME_S = 600  # it drives home when nobody has used it for this long
# The joystick. Without new commands the robot stops by itself after about a second; this is quicker.
HOLD_S, EVERY_S = 0.6, 0.1
FORWARD, BACK, TURN = 0.25, 0.15, 1.0  # m/s, m/s, rad/s
AHEAD_M = (0.3, 0.65)  # where to look for the edge of the map; the second one bridges doorways
BODY_M, HALF_M = 0.17, 0.15  # from its middle to its front, and half its width
SLOW_M, STOP_M, NEARLY = 0.45, 0.07, 0.4  # free space to a wall or furniture: drive at this part of the speed from here, and no further from there
BLIND_M = 1.0  # leaving its dock the position stands still for some seconds. Until it moves, count what was driven, and no further than this
ARRIVE_S, ARRIVE_EVERY_S, THERE_M = 90, 0.5, 0.4
PHOTO_S, AGAIN_S, GAP_S = 16, 7, 10.5  # longest wait for a photo, when to ask once more, and how long the robot ignores a new request
STILL_S, LOST_S = 0.5, 3  # it takes no photo while it moves
STOPS = 8  # photos in one view all around. Each sees more than 120 degrees, so one missed photo leaves no hole
NEAR, STUCK_S, SETTLE_S = 0.07, 4, 0.6  # rad that is close enough, seconds without turning, seconds until it stands still
TICK_S = 0.1


def turned(a: float, b: float) -> float:
    return abs(math.remainder(a - b, math.tau))


class Drive:
    """What people do with the robot by hand. Lives as long as Home Assistant, because saving a spot reloads AutoMatic."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.screens: frozenset[Callable[[dict[str, Any]], None]] = frozenset()
        self.state, self.error = "ready", None  # ready, driving, photo, look or error
        self.follow = self.away = False
        self.blocked = ""  # why it does not go further
        self.around: dict[str, Any] | None = None  # the last view all around
        self._file: Store = Store(hass, 1, f"{DOMAIN}.around")
        self._cells: dict[tuple[int, int], bytes] = {}
        self._cells_new, self._floor = False, None
        self._job: asyncio.Task | None = None
        self._stick: asyncio.Task | None = None
        self._following: asyncio.Task | None = None
        self._telling: asyncio.Task | None = None
        self._marking: asyncio.Task | None = None
        self._idle: asyncio.TimerHandle | None = None
        self._camera = asyncio.Lock()
        self._speed, self._speed_at = (0.0, 0.0), -HOLD_S
        self._photo_ok, self._home_at, self._deaf = 0.0, -60.0, 0.0

    async def load(self) -> None:
        self.around = await self._file.async_load()

    # ── who and what ──
    @property
    def entry(self) -> Any:
        if entry := next(iter(self.hass.config_entries.async_entries(DOMAIN)), None):
            return entry
        raise HomeAssistantError("AutoMatic is not set up")

    @property
    def config(self) -> dict[str, Any]:
        return {**DEFAULTS, **self.entry.data, **self.entry.options}

    @property
    def rover(self) -> Any:
        if self.entry.state is ConfigEntryState.LOADED:
            return self.entry.runtime_data
        raise HomeAssistantError("AutoMatic is starting. Try again in a moment")

    @property
    def link(self) -> Link:
        return Link(self.hass, self.config[CONF_ROBOT])

    def _may_drive(self) -> None:
        if self.rover.running:
            raise HomeAssistantError("It is on a round. Stop that first")
        if self.link.doing() in ("cleaning", "paused"):
            raise HomeAssistantError("It is cleaning. Stop the clean first")
        if (battery := self.link.battery()) is not None and battery < MIN_BATTERY:
            raise HomeAssistantError("Its battery is too low")

    def _may_save(self) -> None:
        if self.rover.running or self.rover.alert.counting:
            raise HomeAssistantError("It is on a round. Stop that first")

    def _photos_on(self) -> bool:
        return not matic.photos_off(self.hass, self.config[CONF_ROBOT])

    # ── open pages ──
    @callback
    def listen(self, send: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        self.screens = self.screens | {send}
        self._cells_new = True
        if self._telling:
            self._telling.cancel()  # start over, so that a new page gets everything
        self._telling = self.hass.async_create_background_task(self._tell(), f"{DOMAIN} page")

        @callback
        def gone() -> None:
            self.screens = self.screens - {send}
            if not self.screens:  # a lost phone: let go of the stick, no more photos
                self._speed, self.follow = (0.0, 0.0), False

        return gone

    def _where(self) -> dict[str, Any]:
        pose = self.link.pose()
        return {"at": None if pose is None else [round(pose.x, 3), round(pose.y, 3), None if pose.heading is None else round(math.degrees(pose.heading), 1)]}

    def _status(self) -> dict[str, Any]:
        link, pose = self.link, self.link.pose()
        room = link.room_at(pose.x, pose.y) if pose else None
        entry = self.entry
        return {
            "state": self.state, "error": self.error, "follow": self.follow, "blocked": self.blocked, "doing": link.doing(), "battery": link.battery(),
            "room": room.name if room else None, "photo": link.photo(), "around": self.around, "round": entry.state is ConfigEntryState.LOADED and entry.runtime_data.running,
            "photos_off": not self._photos_on(),
        }

    def _plan(self) -> dict[str, Any]:
        plan, config = self.link.plan(), self.config
        use = {name: USE_PET for name in config[CONF_PET_SPOTS]} | {name: USE_ALWAYS for name in config[CONF_SPOTS]}
        mine = [s | {"use": use.get(s["name"])} for s in plan["spots"] if not s["name"].startswith(MINE) and not s["name"].endswith(tuple(ASIDE))]
        return {"plan": plan | {"spots": mine}}

    @staticmethod
    def _marks(pages: dict[tuple[int, int], bytes]) -> dict[str, Any] | None:
        """All furniture as one black and white picture, bottom row first."""
        if not pages:
            return None
        xs, ys, n = [x for x, _ in pages], [y for _, y in pages], SIDE // COARSE
        left, low, wide, high = min(xs), min(ys), (max(xs) - min(xs) + 1) * n, (max(ys) - min(ys) + 1) * n
        bits = bytearray((wide * high + 7) // 8)
        for (px, py), cells in pages.items():
            for i, full in enumerate(cells):
                if full:
                    at = ((py - low) * n + i // n) * wide + (px - left) * n + i % n
                    bits[at >> 3] |= 1 << (at & 7)
        return {"x": round(left * SIDE * CELL, 3), "y": round(low * SIDE * CELL, 3), "cell": CELL * COARSE, "w": wide, "h": high, "bits": base64.b64encode(bits).decode()}

    @callback
    def _page(self, x: int, y: int, cells: bytes) -> None:
        if self._cells.get((x, y)) != cells:
            self._cells[x, y], self._cells_new = cells, True

    async def _tell(self) -> None:
        """Position ten times a second, new walls and furniture once a second, the rest less often, and only what changed."""
        told: dict[str, Any] = {}
        tick = 0

        def send(kind: str, message: dict[str, Any]) -> None:
            if told.get(kind) != message:
                told[kind] = message
                for screen in self.screens:
                    screen(message)

        try:
            while self.screens:
                try:
                    send("where", self._where())
                    if tick % 4 == 0:
                        send("status", self._status())
                    if tick % 20 == 0:
                        if (now := getattr(self.link.floor(), "mission_id", None)) != self._floor:  # another floor: other furniture
                            self._floor, self._cells, self._cells_new = now, {}, True
                            self._watch_marks(again=True)
                        send("plan", self._plan())
                        self._watch_marks()
                    if self._cells_new and tick % 10 == 5:
                        self._cells_new = False
                        send("marks", {"marks": await self.hass.async_add_executor_job(self._marks, dict(self._cells))})
                except Exception as err:  # noqa: BLE001 - one bad moment must not end the live map
                    if not isinstance(err, HomeAssistantError):
                        _LOGGER.debug("Page: %r", err)
                    send("status", {"state": "error", "doing": None, "error": str(err) if isinstance(err, HomeAssistantError) else "This version of the Matic integration does not offer what driving needs. The watchdog is not affected"})
                    await asyncio.sleep(2)
                tick += 1
                await asyncio.sleep(TICK_S)
        finally:
            if not self.screens and self._marking:
                self._marking.cancel()

    @callback
    def _watch_marks(self, *, again: bool = False) -> None:
        if again and self._marking:
            self._marking.cancel()
        if not again and self._marking and not self._marking.done():
            return

        async def watch() -> None:
            try:
                await self.link.marks(self._page)
            except Exception as err:  # noqa: BLE001 - the map works without furniture
                _LOGGER.debug("Furniture: %r", err)
                await asyncio.sleep(30)

        self._marking = self.hass.async_create_background_task(watch(), f"{DOMAIN} furniture")

    # ── jobs ──
    async def _end(self, *tasks: asyncio.Task | None) -> None:
        for task in tasks:
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def let_go(self) -> None:
        """Everything by hand ends here: someone pressed stop, or a run needs the robot."""
        self.follow, moving = False, self._stick is not None and not self._stick.done()
        self._speed = (0.0, 0.0)
        self._deaf = monotonic() + HOLD_S
        await self._end(self._following, self._stick)
        await self._end(self._job)  # the stick may have started one
        if moving:
            try:
                await self.link.speed(0, 0)
            except Exception as err:  # noqa: BLE001 - it stops by itself without commands
                _LOGGER.debug("Stop: %r", err)
        self.blocked, self.state, self.error = "", "ready", None
        if self._idle:
            self._idle.cancel()

    async def _start(self, job: Callable[[], Awaitable[None]], state: str) -> None:
        await self._end(self._job)
        if self.rover.running:  # it began in the meantime
            raise HomeAssistantError("It is on a round. Stop that first")
        self.state, self.error = state, None
        self._used()

        async def run() -> None:
            try:
                await job()
                self.state = "ready"
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - shown on the page
                _LOGGER.info("By hand: %r", err)
                self.state, self.error = "error", matic.words(err)

        self._job = self.hass.async_create_background_task(run(), f"{DOMAIN} by hand")

    @callback
    def _used(self) -> None:
        if self._idle:
            self._idle.cancel()
        self._idle = self.hass.loop.call_later(IDLE_HOME_S, lambda: self.hass.async_create_background_task(self._forgotten(), f"{DOMAIN} idle"))

    async def _forgotten(self) -> None:
        try:
            if self.away and not self.rover.running and self.link.doing() == "out":
                await self.home()
        except HomeAssistantError as err:
            _LOGGER.warning("It was left standing and could not be sent home: %s", err)

    async def home(self) -> None:
        await self.let_go()
        self.away, self._home_at = False, monotonic()
        if self.rover.running:
            await self.rover.stop(home=True)
        else:
            await self.hass.services.async_call("vacuum", "return_to_base", {"entity_id": self.config[CONF_ROBOT]}, blocking=True)

    async def stop(self, who: Context) -> None:
        """Stand still. On its way to a place it gets a new one: where it is now."""
        driving = self.state == "driving" and not self.held()
        await self.let_go()
        if driving and (pose := self.link.pose()):
            await self.send(pose.x, pose.y, who)
        if self.away:
            self._used()

    # ── a tap on the map ──
    async def send(self, x: float, y: float, who: Context | None = None) -> None:
        room, key = self.link.room_at(x, y), self.link.map_key()
        if room is None:
            raise HomeAssistantError("That is outside the rooms it knows")
        if key is None:
            raise HomeAssistantError("Its map is not ready yet")
        await self.hass.services.async_call(MATIC, "go_to_spot", {"entity_id": self.config[CONF_ROBOT], "room": room.id, "x": x, "y": y, "map_session_key": key}, blocking=True, context=who)

    async def go(self, x: float, y: float, who: Context) -> None:
        self._may_drive()
        await self._end(self._job, self._stick)
        self._may_drive()
        self.away = True
        await self.send(x, y, who)

        async def job() -> None:
            await self.arrive()
            if not self.follow and self._photos_on():
                self.state = "photo"
                await self.photo()

        await self._start(job, "driving")

    async def arrive(self, at: tuple[float, float] | None = None) -> None:
        """Wait until it stands still. at: where it has to be then; standing still elsewhere is only waiting for somebody to pass."""
        began, moved, still, last = monotonic(), False, 0, self.link.pose()
        while monotonic() - began < ARRIVE_S:
            await asyncio.sleep(ARRIVE_EVERY_S)
            now = self.link.pose()
            moving = self._moved(last, now)
            last, moved, still = now, moved or moving, 0 if moving else still + 1
            there = at is None or (now is not None and math.hypot(now.x - at[0], now.y - at[1]) < THERE_M)
            if still >= (3 if moved and there else 12 if there else 30):
                if there:
                    return
                break
        raise HomeAssistantError("It did not get there")

    # ── the joystick ──
    def held(self) -> bool:
        return monotonic() - self._speed_at < HOLD_S and any(self._speed) and not self.blocked

    def _clear(self, linear: float, blind: float = 0.0) -> bool:
        """With a joystick the robot plans no path, so look for no-go zones, stairs and the edge of the map here."""
        link, pose = self.link, self.link.pose()
        if pose is None or pose.heading is None:
            return False
        near, far = ((pose.x + math.copysign(d, linear) * math.cos(pose.heading), pose.y + math.copysign(d, linear) * math.sin(pose.heading)) for d in (blind + a for a in AHEAD_M))
        return not link.keep_out(*near) and bool(link.room_at(*near) or link.room_at(*far))

    def _ahead(self, blind: float = 0.0) -> float:
        """Free metres in front of it (it stands this much further than its position says), as wide as it is, up to the first wall or piece of furniture on its map."""
        pose, cell, n = self.link.pose(), CELL * COARSE, SIDE // COARSE
        if pose is None or pose.heading is None:
            return 0.0
        c, s = math.cos(pose.heading), math.sin(pose.heading)
        for step in range(math.ceil((SLOW_M + blind) / cell) + 1):
            d, full = BODY_M + step * cell, 0
            for side in range(-int(HALF_M / cell), int(HALF_M / cell) + 1):
                x, y = math.floor((pose.x + c * d - s * side * cell) / cell), math.floor((pose.y + s * d + c * side * cell) / cell)
                if (page := self._cells.get((x // n, y // n))) and page[y % n * n + x % n]:
                    full += 1
            if full > 1:
                return step * cell - blind
        return math.inf

    async def joystick(self, forward: float, turn: float) -> None:
        """Speeds from -1 to 1, repeated while the stick is held. Zeros, or nothing for a moment: stop."""
        if not (forward or turn):
            self._speed, self._deaf = (0.0, 0.0), 0.0
            return
        self._may_drive()
        if monotonic() < self._deaf:  # someone pressed stop while this stick was held: it counts again after it was let go
            self._deaf = monotonic() + HOLD_S
            return
        self._speed, self._speed_at = (forward * (FORWARD if forward > 0 else BACK), turn * TURN), monotonic()
        self._used()
        if self._stick and not self._stick.done():
            return
        self.away = True
        self._stick = self.hass.async_create_background_task(self._steer(), f"{DOMAIN} joystick")

    async def _steer(self) -> None:
        await self._end(self._job)
        self.state, self.error, zeros, was, blind, at = "driving", None, 0, self.link.pose(), 0.0, monotonic()
        try:
            while zeros < 3:
                linear, angular = self._speed if monotonic() - self._speed_at < HOLD_S else (0.0, 0.0)
                now = self.link.pose()
                if self._moved(was, now):
                    was, blind = now, 0.0
                free = self._ahead(blind) if linear > 0 else math.inf
                self.blocked = "" if not linear else "edge" if not self._clear(linear, blind) else "close" if free < STOP_M else "stuck" if blind > BLIND_M else ""
                linear = 0.0 if self.blocked else linear * NEARLY if free < SLOW_M else linear
                zeros = zeros + 1 if not (linear or angular or self.blocked) else 0
                await self.link.speed(linear, angular)
                await asyncio.sleep(EVERY_S)
                blind, at = blind + abs(linear) * (monotonic() - at), monotonic()
            self.state = "ready"
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - the robot stops by itself when the commands stop
            _LOGGER.warning("Joystick: %r", err)
            self._speed, self.state, self.error = (0.0, 0.0), "error", matic.words(err)
        finally:
            self.blocked = ""
        if self.state == "ready" and not self.follow and not self.rover.running and self._photos_on():
            await self._start(self.photo, "photo")  # show where it is now

    # ── photos ──
    def _moved(self, was: Any, now: Any) -> bool:
        return bool(was and now) and (math.hypot(now.x - was.x, now.y - was.y) > 0.02 or turned(now.heading or 0, was.heading or 0) > 0.03)

    async def snap(self) -> None:
        self._may_drive()
        await self._start(self.photo, "photo")

    async def photo(self) -> None:
        async with self._camera:
            await self._photo()

    async def _photo(self) -> None:
        link = self.link
        if not self._photos_on():
            raise HomeAssistantError("Photos are off for this robot. Turn them on under Configure, Rooms and places")
        await asyncio.sleep(max(0, self._photo_ok - monotonic()))
        while True:  # first it has to stand still
            was, holding = link.pose(), self.held()
            await asyncio.sleep(STILL_S)
            if not (holding or self.held() or self._moved(was, link.pose())):
                break
        before, began, moved, again = (link.photo() or {}).get("id"), monotonic(), None, False
        self._photo_ok = began + GAP_S
        await link.snap()
        was, looked = link.pose(), monotonic()
        while (now := monotonic()) - began < PHOTO_S:
            await asyncio.sleep(0.05)
            if moved is None and (self.held() or self._moved(was, link.pose())):
                moved, self._photo_ok = now, 0.0
            if now - looked > 0.3:
                was, looked = link.pose(), now
            if (photo := link.photo()) and photo["id"] != before:
                if moved is None:
                    await self._ready_again()
                if self.config[CONF_CLEAR]:  # it holds about ten and then takes no more
                    self.hass.async_create_background_task(matic.async_free(self.hass, link.robot, {photo["id"]}), f"{DOMAIN} free the robot")
                return
            if moved and now - moved > LOST_S:
                return  # it drove off first
            if not again and not moved and now - began > AGAIN_S:
                again = True
                await link.snap()
        raise HomeAssistantError("No photo came back this time")

    async def _ready_again(self) -> None:
        """After a photo it shows an animation for about six seconds and takes no other photo. A speed of zero ends that. Never while it has something else to do."""
        if self.link.doing() != "out" or self.state == "driving" or monotonic() - self._home_at < 15:
            return
        try:
            await self.link.speed(0, 0)
            self._photo_ok = 0.0
        except Exception as err:  # noqa: BLE001 - the next photo waits a little longer
            _LOGGER.debug("Animation: %r", err)

    async def set_follow(self, on: bool) -> None:
        """Photo after photo, also between drives, as long as a page is open."""
        if not on:
            self.follow = False
            await self._end(self._following)
            return
        self._may_drive()
        self.follow = True
        if self._following is None or self._following.done():
            self._following = self.hass.async_create_background_task(self._photos(), f"{DOMAIN} follow")

    async def _photos(self) -> None:
        misses = 0
        while self.follow and self.screens:
            try:
                self._may_drive()
                if self.state == "look" or self.link.doing() == "returning":
                    await asyncio.sleep(0.5)
                    continue
                self._used()
                await self.photo()
                misses = 0
                if self.state == "error":
                    self.state, self.error = "ready", None
            except Exception as err:  # noqa: BLE001 - shown on the page
                misses += 1
                if misses > 2:
                    self.state, self.error = "error", matic.words(err)
                    break
                await asyncio.sleep(2)
        self.follow = False

    # ── a view all around ──
    async def look(self) -> None:
        self._may_drive()
        if self.link.doing() == "docked":
            raise HomeAssistantError("Drive it off its dock first")
        pose = self.link.pose()
        if pose is None or pose.heading is None:
            raise HomeAssistantError("Its position is not known yet")
        await self._end(self._stick)
        self.away = True
        await self._start(self._look, "look")

    async def _look(self) -> None:
        link, shots = self.link, []
        first = link.pose().heading
        for stop in range(STOPS):
            self._still_looking()
            if stop:
                await self.face(first + stop * math.tau / STOPS, self._still_looking)
            self._used()
            before = (link.photo() or {}).get("id")
            try:
                await self.photo()
            except HomeAssistantError as err:
                _LOGGER.info("All around, photo %s: %s", stop + 1, err)
            pose, photo = link.pose(), link.photo()
            if photo is None or photo["id"] == before:
                continue
            shots.append({"url": photo["url"], "h": round(math.degrees(pose.heading), 1), "x": round(pose.x, 3), "y": round(pose.y, 3)})
            self.around = {"at": photo["at"], "of": STOPS, "shots": list(shots)}
        if len(shots) < STOPS - 2:
            raise HomeAssistantError("Too many photos were missed. Try again")
        await self._file.async_save(self.around)

    def _still_looking(self) -> None:
        """Nobody watches any more, or it has something else to do."""
        self._may_drive()
        if not self.screens or self.link.doing() in ("returning", "docked"):
            raise HomeAssistantError("Stopped looking around")

    async def face(self, heading: float, check: Callable[[], None]) -> None:
        """Turn on the spot. The position is about half a second old, so go slowly, let it settle and look again."""
        link = self.link

        def off() -> float:
            return math.remainder(heading - link.pose().heading, math.tau)

        for _ in range(2):
            seen, seen_at = link.pose().heading, monotonic()
            try:
                while abs(off()) > NEAR:
                    check()
                    if turned(link.pose().heading, seen) > 0.03:
                        seen, seen_at = link.pose().heading, monotonic()
                    elif monotonic() - seen_at > STUCK_S:
                        raise HomeAssistantError("It cannot turn here. Drive it to a more open place")
                    await link.speed(0, math.copysign(min(0.6, max(0.2, abs(off()) * 0.9)), off()))
                    await asyncio.sleep(EVERY_S)
            finally:
                for _zero in range(3):
                    await link.speed(0, 0)
            await asyncio.sleep(SETTLE_S)
            if abs(off()) < 2 * NEAR:
                return

    # ── photo spots, placed on the map ──
    async def save(self, name: str, at: dict[str, float], use: str, who: Context) -> None:
        """A new spot, or a known one that moves. Saving reloads AutoMatic, so not in the middle of a round."""
        self._may_save()
        name, config = name.strip(), self.config
        robot, known = config[CONF_ROBOT], {s["name"] for s in self.link.plan()["spots"]}
        if not name or name.startswith(MINE) or name.endswith(tuple(ASIDE)):
            raise HomeAssistantError("Give it another name")
        if name in known:
            saved = await matic.async_move_place(self.hass, robot, name, at, who, toward=use == USE_PET)
        else:
            saved = await matic.async_save_place(self.hass, robot, name, toward=use == USE_PET, at=at, who=who)
        self._remember(name, saved, use)

    async def forget(self, name: str, who: Context) -> None:
        self._may_save()
        await matic.async_forget_place(self.hass, self.config[CONF_ROBOT], name, who)
        self._remember(name, [], None)

    @callback
    def _remember(self, name: str, saved: list[str], use: str | None) -> None:
        views, config = {name, *(name + end for end in ASIDE)}, self.config
        lists = {}
        for field, kind in ((CONF_SPOTS, USE_ALWAYS), (CONF_PET_SPOTS, USE_PET)):
            keep, at = [s for s in config[field] if s not in views], next((i for i, s in enumerate(config[field]) if s in views), len(config[field]))
            lists[field] = [*keep[:at], *saved, *keep[at:]] if use == kind else keep
        self.hass.config_entries.async_update_entry(self.entry, options={**self.entry.options, **lists})

    async def try_spot(self, name: str, who: Context) -> None:
        """Drive there the way an alarm would, one photo, and home."""
        self._may_drive()
        self.rover.start("try", f"Try: {name}", first=name, by=who)


NUMBER = vol.Coerce(float)
SPOT = {vol.Required("name"): vol.All(str, vol.Length(1, 60))}
PLACE = {vol.Required(k): vol.All(NUMBER, vol.Range(-1000, 1000)) for k in ("x", "y")}
PART = vol.All(NUMBER, vol.Range(-1, 1))
ACTIONS: dict[str, tuple[dict, Callable[[Drive, dict[str, Any], Context], Awaitable[None]]]] = {
    "joystick": ({vol.Required("forward"): PART, vol.Required("turn"): PART}, lambda d, m, _: d.joystick(m["forward"], m["turn"])),
    "go": (PLACE, lambda d, m, who: d.go(m["x"], m["y"], who)),
    "photo": ({}, lambda d, _m, _w: d.snap()),
    "follow": ({vol.Required("on"): bool}, lambda d, m, _: d.set_follow(m["on"])),
    "look": ({}, lambda d, _m, _w: d.look()),
    "stop": ({}, lambda d, _m, who: d.stop(who)),
    "home": ({}, lambda d, _m, _w: d.home()),
    "save": (
        SPOT | PLACE | {vol.Required("heading"): vol.All(NUMBER, vol.Range(-360, 360)), vol.Required("use"): vol.In((USE_ALWAYS, USE_PET))},
        lambda d, m, who: d.save(m["name"], {k: m[k] for k in ("x", "y", "heading")}, m["use"], who),
    ),
    "forget": (SPOT, lambda d, m, who: d.forget(m["name"], who)),
    "try": (SPOT, lambda d, m, who: d.try_spot(m["name"], who)),
}
