"""The watchdog protocol: a quick look at every area, then a closer one, with every photo checked as it arrives.

The robot is only ever asked for official photo trips. Its own integration decides whether a trip may start,
keeps it out of no-go zones and no-photo rooms, watches the battery and sends it home.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from time import monotonic
from typing import Any

import voluptuous as vol
from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import matic, rules, store
from .alert import Alert
from .clean import Clean, Ended
from .const import (
    ALARM_BUILT_IN,
    ALARM_EXISTING,
    CONF_AI,
    CONF_ALARM_MODE,
    CONF_CLEAR,
    CONF_HAZARDS,
    CONF_KEEP_DAYS,
    CONF_PANEL,
    CONF_PEOPLE,
    CONF_PET_SENSORS,
    CONF_PET_SPOTS,
    CONF_ROBOT,
    CONF_ROOM_SPOTS,
    CONF_ROOMS,
    CONF_SPOTS,
    CONF_TELL,
    DEFAULTS,
    DOMAIN,
    DRIVE,
    EVENT_FINISHED,
    EVENT_PET,
    MATIC,
    MAX_MB,
    MAX_PHOTOS,
    PHOTO_TAKEN,
    SIDES,
    TELL_ODD,
    TRIP,
    TURNS,
)

_LOGGER = logging.getLogger(__name__)
NO_MAP = "photo_tour_rooms_unavailable"  # that integration's reason while the robot's map is not loaded
NO_PHOTO = "photo_tour_no_photo"
MAP_WAIT_S, MAP_RETRY_S = 120, 5
DOCK_WAIT_S, DOCK_POLL_S = 300, 1
PARKED_S = 20  # standing still this long after a trip: it is not on its way home, someone drove it there
STUCK_S = 45  # it stands at a stop and no photo comes, usually too close to furniture to turn. A photo takes about 15 s, that integration waits three minutes.
AI_S, AI_TRIES = 60, 2  # seconds for one photo, and how often in a row it may run out of time
QUESTION = (
    "This photo was taken by a small robot on the floor of a home. person: is a real human in it, or any part of one? "
    "People may stand, sit, or lie on a couch or bed, be far away and small, half hidden behind furniture, or show only legs, feet, an arm or a hand. "
    "Look at every couch, chair, doorway and dark corner. Not a person: pets, statues, toys, pictures, people on a TV, reflections, coats, empty shoes. "
    "note: at most 12 words about what you see."
)
SURE = (  # neutral on purpose: a version that warned about couches and shadows also dismissed a real leg
    "Photo from a robot vacuum on the floor of a home. A white curved edge at the bottom is the robot itself: ignore it. "
    "person: is any part of a real human in it (legs, feet, hand, arm, head, back or a silhouette, also cut off at the edge)? Dogs, statues, pictures, clothes and furniture do not count. "
    "note: at most 12 words about the human, or about what is there instead."
)
STRUCTURE = {
    "person": {"description": "A real person is visible", "required": True, "selector": {"boolean": {}}},
    "note": {"description": "What stands out", "required": True, "selector": {"text": {}}},
}
PET_QUESTION = (
    "This photo was taken by a small robot on the floor of a home, looking for the family's dog or cat. pet: is a real animal in it, also partly visible, far away, "
    "against a bright window, curled up on a couch or bed, under furniture or in a crate? Toys, statues and pictures do not count. person: is a real person visible? "
    "note: at most 12 words, what the animal does and where, or what stands out."
)
PET_CLOSER = (
    "This is the upper part of a photo taken by a small robot on the floor of a home, looking up, to find the family's dog or cat. pet: is any part of a real animal in it? "
    "Often only a part shows: the back end, legs, a tail, ears or a furry back above the edge of a couch or bed, or a dark or pale shape in front of a bright window. Look along the top edge of every couch and at every seat. "
    "Not a pet: toys, statues, pictures, pillows and blankets. person: is a real person visible? note: at most 12 words, what the animal does and where, or what stands out."
)
PET_STRUCTURE = {**STRUCTURE, "pet": {"description": "A real animal is visible", "required": True, "selector": {"boolean": {}}}}


class Rover:
    """One robot on watch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.config: dict[str, Any] = {**DEFAULTS, **entry.data, **entry.options}
        self.root = Path(hass.config.path(DOMAIN))
        self.alert = Alert(self)
        self.clean = Clean(self)
        self._given: dict[str, Any] | None = None  # a run that made way for another one, with the clean that waits
        self.state = "idle"
        self.run: dict[str, Any] | None = None
        self.panel: Any = None  # the built-in alarm, when that was chosen
        self.pet_last: tuple[str, datetime] | None = None  # shortcut: forgotten when Home Assistant restarts, read the recorder when that matters
        self.looks: dict[str, str] = {}  # room -> the spot it saved there
        self._stale: set[str] = set()  # rooms whose spot was refused: redrawn, another map, or a no-go zone since
        self._saving: list[asyncio.Task] = []
        self._by: Context | None = None  # the person who started this run
        self._looks_file: Store = Store(hass, 1, f"{DOMAIN}.looks")
        self._spent: set[str] = set()  # photos of its own trips that are still on the robot
        self._freeing: asyncio.Task | None = None
        self._sent_out = False  # its last trip may not be back on the dock yet
        self._alone: dict[str, Any] | None = None  # the run that goes on after a disarm, because nobody is home
        self._pet: asyncio.Future[str] | None = None  # set while the robot looks for the pet
        self._task: asyncio.Task | None = None
        self._listeners: set[Callable[[], None]] = set()

    # ── looking around in a room: from a spot it saved there ──
    async def load(self) -> None:
        self.looks = await self._looks_file.async_load() or {}
        await self.clean.load()

    def _known(self) -> dict[str, str]:
        return {room: spot for room, spot in self.looks.items() if room not in self._stale}

    @callback
    def _learn(self, room: str) -> None:
        """It stands in a room, in a place it chose itself. Only an administrator may save that, so only when one started this run."""
        if self.config[CONF_ROOM_SPOTS] and self._by and rules.key(room) not in self._known():
            self._saving.append(self.entry.async_create_task(self.hass, self._save(room, self._by)))

    async def _save(self, room: str, who: Context) -> None:
        if spot := await matic.async_save_room(self.hass, self.config[CONF_ROBOT], room, who):
            self.looks = {**self.looks, rules.key(room): spot}
            self._stale.discard(rules.key(room))
            self._looks_file.async_delay_save(lambda: self.looks, 5)

    @callback
    def _free(self, photo_id: str) -> None:
        """The robot holds about ten photos and then takes no more without a word, so each goes as soon as Home Assistant has it."""
        if not self.config[CONF_CLEAR]:
            return
        self._spent.add(photo_id)

        async def free() -> None:
            while batch := set(self._spent):
                if not await matic.async_free(self.hass, self.config[CONF_ROBOT], batch):
                    return
                self._spent -= batch

        if self._freeing is None or self._freeing.done():
            self._freeing = self.entry.async_create_background_task(self.hass, free(), "auto_matic free the robot")

    async def _look_around(self, run: dict[str, Any], stops: list[dict[str, Any]], sides: int, phase: str) -> None:
        """Every stop from all sides. A room it did not know yet gets one photo first, and the look around right after."""
        known = self._known()
        for trip in rules.split(rules.around(stops, known, sides)):
            before = len(run["photos"])
            try:
                await self._trip(run, trip, phase)
            except (HomeAssistantError, vol.Invalid) as err:
                rooms = {known[rules.key(s["room"])]: s for s in stops if rules.key(s.get("room")) in known}
                refused = {rules.key(rooms[s["viewpoint"]]["room"]) for s in trip if s.get("viewpoint") in rooms}
                if not refused or len(run["photos"]) > before:
                    raise
                # Rooms were redrawn or a no-go zone was added since: do it the simple way, which can also save new spots.
                _LOGGER.warning("Could not look around: %s", matic.words(err))
                known = {k: v for k, v in known.items() if k not in refused}
                self._stale |= refused
                try:
                    await self._trip(run, [rooms.get(s.get("viewpoint"), s) for s in trip], phase)
                except (HomeAssistantError, vol.Invalid):
                    self._stale -= refused  # it was not the spots
                    raise
        now = self._known()
        learned = [s for s in stops if "room" in s and rules.key(s["room"]) in now.keys() - known.keys()]
        for trip in rules.split(rules.around(learned, now, sides)):
            await self._trip(run, trip, phase)

    # ── what entities show ──
    @callback
    def listen(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(update)
        return lambda: self._listeners.discard(update)

    @callback
    def publish(self, state: str | None = None) -> None:
        self.state = state or self.state
        for update in list(self._listeners):
            update()

    # ── alarm: none, the built-in one, or the one you already have ──
    def alarm_state(self) -> str | None:
        if self.config[CONF_ALARM_MODE] == ALARM_BUILT_IN and self.panel:
            return self.panel.state
        if self.config[CONF_ALARM_MODE] == ALARM_EXISTING and (state := self.hass.states.get(self.config.get(CONF_PANEL, ""))):
            return state.state
        return None

    @property
    def can_ring(self) -> bool:
        return self.config[CONF_ALARM_MODE] in (ALARM_BUILT_IN, ALARM_EXISTING)

    async def ring(self) -> bool:
        """Sound the alarm and look whether it really did. An existing alarm may have its own delay: "pending" counts."""
        try:
            if self.config[CONF_ALARM_MODE] == ALARM_BUILT_IN:
                await self.panel.async_alarm_trigger()
                return True
            else:
                await self.hass.services.async_call("alarm_control_panel", "alarm_trigger", {"entity_id": self.config[CONF_PANEL]}, blocking=True)
        except Exception as err:  # noqa: BLE001 - the caller tells the phones
            _LOGGER.error("The alarm did not take it: %s", err)
            return False
        for _ in range(10):
            if self.alarm_state() in ("triggered", "pending"):
                return True
            await asyncio.sleep(0.3)
        return False

    async def seen(self, where: str, note: str, *, asked: bool = False) -> None:
        """Another camera saw someone. asked: by your own automation, which without an alarm is reason enough."""
        out = self.running and bool(self.run and self.run["sent"])
        await self.alert.person(where, note=note, sent=out or (asked and self.alarm_state() is None))

    # ── the pet: what the cameras know ──
    @callback
    def pet_seen(self, entity_id: str, *, now: bool) -> None:
        """A camera of any make started or stopped seeing an animal."""
        state = self.hass.states.get(entity_id)
        self.pet_last = (self.area_of(entity_id) or (state.name if state else entity_id), dt_util.now())
        if now:
            self._found(f"{self.pet_last[0]}: a camera sees it right now.")

    @callback
    def _found(self, text: str) -> None:
        if self._pet and not self._pet.done():
            self._pet.set_result(text)

    def pet_now(self) -> str | None:
        return next((self.area_of(e) or s.name for e in self.config[CONF_PET_SENSORS] if (s := self.hass.states.get(e)) and s.state == "on"), None)

    def pet_where(self) -> str | None:
        return f"Last seen by a camera: {self.pet_last[0]}, {self.pet_last[1]:%H:%M}." if self.pet_last else None

    def _pet_text(self, run: dict[str, Any]) -> str:
        taught = bool(self.config[CONF_PET_SPOTS] or self.config[CONF_SPOTS])
        return rules.pet_summary(run.get("pet"), self.pet_where(), len(run["photos"]), looked=bool(self.config.get(CONF_AI)), taught=taught)

    async def find_pet(self, by: Context | None = None) -> None:
        """The cameras first. The robot only leaves its dock when none of them sees the pet."""
        if self.running:
            raise HomeAssistantError("The robot is already out")
        if where := self.pet_now():
            self.hass.bus.async_fire(EVENT_PET, {"where": where, "note": "", "image": None, "by_robot": False})
            await self.alert.push("Find the pet", f"{where}: a camera sees it right now.")
            return
        self.start("pet", "Find the pet", by=by)

    async def _search(self, run: dict[str, Any]) -> None:
        """Trip after trip until a photo or a camera has the pet. Every trip that is not needed any more is ended."""
        trips = rules.search(self.config[CONF_PET_SPOTS], self.config[CONF_SPOTS], self.config[CONF_ROOMS], self.pet_last and self.pet_last[0], self._known())
        if not trips:
            raise HomeAssistantError("No rooms or places are set up")
        self.publish("find_pet")
        self._pet = self.hass.loop.create_future()
        try:
            for stops in trips:
                trip = asyncio.ensure_future(self._trip(run, stops, "pet"))
                try:
                    await asyncio.wait({trip, self._pet}, return_when=asyncio.FIRST_COMPLETED)
                    if self._pet.done():
                        break
                    trip.result()
                finally:
                    if not trip.done():
                        trip.cancel()
                        await asyncio.gather(trip, return_exceptions=True)
                        if self._pet.done():
                            await self.quietly_home()
            run["pet"] = self._pet.result() if self._pet.done() else None
        finally:
            self._pet = None
        shown = next((p for p in reversed(run["photos"]) if p.get("pet")), None)
        text = self._pet_text(run)
        if run["pet"]:
            self.hass.bus.async_fire(EVENT_PET, {"where": shown["stop"] if shown else self.pet_last and self.pet_last[0], "note": shown["note"] if shown else "", "image": None, "by_robot": bool(shown)})
        await self.alert.push(run["what"], text, self.url(run["id"], "mid", shown["file"]) if shown else None, urgent=not run["pet"])

    # ── starting and stopping ──
    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def area_of(self, entity_id: str) -> str | None:
        """The Home Assistant area of a sensor. A spot or room with that name is looked at first."""
        entity = er.async_get(self.hass).async_get(entity_id)
        if entity is None:
            return None
        device = dr.async_get(self.hass).async_get(entity.device_id) if entity.device_id else None
        area = ar.async_get(self.hass).async_get_area(entity.area_id or (device.area_id if device else None) or "")
        return area.name if area else None

    @callback
    def start(self, kind: str, what: str, *, first: str | None = None, minutes: int = 0, sent: bool = False, by: Context | None = None) -> None:
        """kind: protocol, quick, patrol, check, pet or try. sent: a trigger did this, not a person's button."""
        if self.running:
            if not (sent and self.run and not self.run["sent"]):  # an alarm goes before a round someone asked for
                raise HomeAssistantError("The robot is already out")
            self._given = self.run
            self._task.cancel()  # type: ignore[union-attr]
        self._by = by if by and by.user_id else None
        now = dt_util.now()
        if self.run and now.strftime("%Y%m%d-%H%M%S") == self.run["id"]:
            now += timedelta(seconds=1)  # every run its own folder
        self.run = {
            "id": now.strftime("%Y%m%d-%H%M%S"), "started": now.isoformat(), "what": what, "kind": kind, "sent": sent, "first": first,
            "alarm": self.alarm_state(), "photos": [], "missed": [], "error": None, "judged": None,
        }
        self._task = self.entry.async_create_background_task(self.hass, self._go(self.run, minutes, self._task), "auto_matic run")

    async def stop(self, *, home: bool = False) -> None:
        """Ends the run. A clean it interrupted goes on, unless someone wants the robot home. Return to dock also ends the official trip."""
        self.alert.quiet()
        if home and self.clean.held:  # also without a run: after a restart it drives back to its clean by itself
            await self.clean.drop()
            await self.quietly_home()
        if not self.running:
            return
        self._task.cancel()  # type: ignore[union-attr]
        await asyncio.gather(self._task, return_exceptions=True)  # type: ignore[arg-type]

    @callback
    def disarmed(self) -> None:
        """Someone is home: they can look for themselves, so it comes back. Nobody is: it finishes its round."""
        self.alert.quiet()
        if not (self.running and self.run and self.run["sent"]):
            return
        if self.config[CONF_PEOPLE] and not self.anyone_home():
            self._alone = self.run
            self.entry.async_create_task(self.hass, self.alert.push(self.run["what"], "Alarm disarmed, but nobody is home. The robot finishes its round."))
        else:
            self.entry.async_create_task(self.hass, self.stop())  # it may first drive back to its clean

    @callback
    def came_home(self, event: Event) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new and new.state == "home" and (not old or old.state != "home") and self.running and self._alone is self.run:
            self.entry.async_create_task(self.hass, self.stop())

    async def _home(self) -> None:
        await self.hass.services.async_call("vacuum", "return_to_base", {"entity_id": self.config[CONF_ROBOT]}, blocking=True)

    def out(self) -> bool:
        """On a round, or on its way home from one."""
        state = self.hass.states.get(self.config[CONF_ROBOT])
        return self.running or (self._sent_out and state is not None and state.state in ("returning", "idle"))

    def anyone_home(self) -> bool:
        """A phone nobody can see counts as home."""
        states = [self.hass.states.get(p) for p in self.config[CONF_PEOPLE]]
        return any(s is None or s.state in ("home", "unknown", "unavailable") for s in states)

    def hazard(self) -> str | None:
        return next((s.name for e in self.config[CONF_HAZARDS] if (s := self.hass.states.get(e)) and s.state == "on"), None)

    async def _go(self, run: dict[str, Any], minutes: int, before: asyncio.Task | None) -> None:
        folder, state = self.root / run["id"], "done"
        try:
            if before and not before.done():
                await asyncio.wait({before})
            await self.hass.data[DRIVE].let_go()  # whoever drives it by hand: this goes first
            if hazard := self.hazard():
                raise HomeAssistantError(f"It stays on its dock: {hazard}")
            if run["kind"] == "protocol":  # something happened: the clean can wait. A round someone wants cannot interrupt it
                await self.clean.hold()
            if run["kind"] == "try":  # one spot, the way an alarm would go there
                self.publish("quick_look")
                await self._trip(run, [{"viewpoint": run["first"]}], "quick")
                if not run["photos"]:
                    run["error"], state = next((m["why"] for m in run["missed"] if m["why"]), None) or "No photo came back from there", "failed"
                return
            if run["kind"] == "pet":
                await self._search(run)
                return
            stops = rules.order(self.config[CONF_SPOTS], self.config[CONF_ROOMS], run["first"], run["what"], matic.homes(self.hass, self.config[CONF_ROBOT]))
            if not stops:
                raise HomeAssistantError("No rooms or places are set up")
            self.publish("quick_look")
            if run["kind"] == "protocol":  # something happened: first one fast photo of everywhere
                await self._trip(run, stops, "quick")
            else:
                await self._look_around(run, stops, SIDES, "quick")
            missed = {m["stop"] for m in run["missed"]}  # not again in this run: it costs time that the other places need
            stops = [stop for stop in stops if rules.name_of(stop) not in missed]
            shown: dict[str, dict[str, Any]] = {}  # one photo of each area, the one with a person when there is one
            for photo in run["photos"]:
                if photo["stop"] not in shown or (photo["person"] and not shown[photo["stop"]]["person"]):
                    shown[photo["stop"]] = photo
            areas, looked = await self.hass.async_add_executor_job(store.sheet, folder, list(shown.values())), bool(self.config.get(CONF_AI))
            tell = areas if run["kind"] != "check" else self.config[CONF_TELL] != TELL_ODD or rules.odd(run["photos"], len(run["missed"]), looked=looked)
            if tell:
                text = f"Quick look. {rules.summary(run['photos'], len(run['missed']), None, looked=looked)}{' Its clean waits.' if self.clean.held else ''}"
                await self.alert.push(run["what"], text, self.url(run["id"], "full", "areas.jpg") if areas else None, urgent=run["sent"])
            if run["kind"] == "protocol":
                self.publish("closer_look")
                await self._look_around(run, stops, TURNS if len(stops) * TURNS <= MAX_PHOTOS else SIDES, "closer")
            end = monotonic() + minutes * 60
            while stops and run["kind"] == "patrol" and monotonic() < end:
                self.publish("patrol")
                await self._look_around(run, stops, SIDES, "patrol")
        except asyncio.CancelledError:
            state = "stopped"
            if not self.clean.held:
                await asyncio.shield(self.quietly_home())
            raise
        except HomeAssistantError as err:
            run["error"], state = matic.words(err), "failed"
            await self.alert.push(run["what"], f"The robot could not look: {run['error']}", urgent=run["sent"])
        except Exception:
            run["error"], state = "Unexpected error, see the log", "failed"
            _LOGGER.exception("Run failed")
            await self.alert.push(run["what"], "The robot could not finish: unexpected error, see the log.", urgent=run["sent"])
        finally:
            await asyncio.shield(self._finish(run, folder, state))
            if self._given is not run:  # otherwise the next run has the clean, and lets it go on
                await self.clean.go_back()

    async def quietly_home(self) -> None:
        try:
            await self._home()
        except Exception as err:  # noqa: BLE001 - it docks by itself after ten minutes
            _LOGGER.warning("Return to dock failed: %s", err)

    async def _finish(self, run: dict[str, Any], folder: Path, state: str) -> None:
        run["state"] = state
        try:
            await self.hass.async_add_executor_job(store.write, folder, run)
            await self.prune()
        except OSError as err:
            _LOGGER.error("Could not save the run: %s", err)
        if self.run is run:
            self.publish(state)
        text = rules.summary(run["photos"], len(run["missed"]), run["error"], looked=bool(self.config.get(CONF_AI)))
        if run["kind"] == "pet" and not run["error"]:
            text = self._pet_text(run)
        self.hass.bus.async_fire(EVENT_FINISHED, {"id": run["id"], "state": state, "summary": text, "photos": len(run["photos"])})
        if run["kind"] not in ("quick", "check", "pet", "try") and state == "done":
            await self.alert.push(run["what"], text, self.url(run["id"], "full", "areas.jpg") if run["photos"] else None)

    async def prune(self, _now=None) -> None:
        await self.hass.async_add_executor_job(store.prune, self.root, int(self.config[CONF_KEEP_DAYS]), MAX_MB)

    # ── one official photo trip ──
    async def _docked(self) -> None:
        """Every trip ends with a drive home, and that integration takes no new trip before the robot is there. An alarm that breaks off a round waits here too."""
        now = monotonic()
        end, parked = now + DOCK_WAIT_S, now + PARKED_S
        while (state := self.hass.states.get(self.config[CONF_ROBOT])) and state.state in (("returning", "idle") if self._sent_out else ("returning",)):
            if monotonic() >= (parked if state.state == "idle" else end):
                break  # the trip itself says what is wrong
            await asyncio.sleep(DOCK_POLL_S)
        self._sent_out = False

    def _checking(self, run: dict[str, Any], phase: str) -> tuple[asyncio.Queue, asyncio.Task]:
        """Photos put in the line are checked one by one while the robot drives on. None ends it."""
        line: asyncio.Queue = asyncio.Queue()

        async def look() -> None:
            while (photo := await line.get()) is not None:
                try:
                    await self._photo(run, photo, phase)
                except Exception as err:  # noqa: BLE001 - one bad photo must not end the trip
                    _LOGGER.warning("Photo skipped: %r", err)

        return line, self.hass.async_create_background_task(look(), "auto_matic photos")

    async def _visits(self, run: dict[str, Any], stops: list[dict[str, Any]], phase: str) -> None:
        """The same as a trip, while a clean waits."""
        line, looking = self._checking(run, phase)
        try:
            for stop in stops:
                if hazard := self.hazard():
                    raise HomeAssistantError(f"It stopped looking: {hazard}")
                try:
                    async for photo in self.clean.look(stop):
                        line.put_nowait(photo)
                except Ended:
                    raise
                except (HomeAssistantError, vol.Invalid) as err:
                    run["missed"].append({"stop": rules.name_of(stop), "why": matic.words(err)})
            line.put_nowait(None)
            await asyncio.gather(looking, return_exceptions=True)
        finally:
            looking.cancel()

    async def _trip(self, run: dict[str, Any], stops: list[dict[str, Any]], phase: str) -> None:
        await self._docked()
        if hazard := self.hazard():
            raise HomeAssistantError(f"It stays on its dock: {hazard}")
        robot = self.config[CONF_ROBOT]
        photos: dict[str, int] = {}
        moved = dt_util.utcnow()
        if await matic.async_problem(self.hass):
            raise HomeAssistantError("The connection to the robot is missing. See Settings > Repairs.")
        if (state := self.hass.states.get(robot)) is None or state.state == "unavailable":
            raise HomeAssistantError("The robot is not connected. Is it on and on your Wi-Fi?")
        if self.clean.held:
            await self._visits(run, stops, phase)
            return

        @callback
        def taken(event: Event) -> None:
            nonlocal moved
            if event.data.get("entity_id") == robot:
                name = str(event.data.get("viewpoint") or event.data.get("room"))
                photos[name], moved = photos.get(name, 0) + 1, dt_util.utcnow()
                if "viewpoint" not in event.data:
                    self._learn(rules.name_of(event.data))
                self._free(event.data["photo_id"])
                line.put_nowait(dict(event.data))

        async def stuck() -> None:
            began = moved
            while True:
                await asyncio.sleep(DOCK_POLL_S)
                state = self.hass.states.get(robot)
                if state and state.state == "idle" and state.last_changed > began and dt_util.utcnow() - max(state.last_changed, moved) > timedelta(seconds=STUCK_S):
                    return

        rest: list[dict[str, Any]] = []
        line, looking = self._checking(run, phase)
        unsub = self.hass.bus.async_listen(PHOTO_TAKEN, taken)
        try:
            self._sent_out = True
            driving, standing = asyncio.ensure_future(self._drive(stops)), asyncio.ensure_future(stuck())
            try:
                await asyncio.wait({driving, standing}, return_when=asyncio.FIRST_COMPLETED)
                if driving.done():
                    result = driving.result()
                else:
                    at, rest = rules.left(stops, photos)
                    where = rules.name_of(at)
                    result = {"missed": [{**at, "message": f"The robot stopped at {where} but took no photo. It probably could not turn to the saved direction: move that spot a little away from furniture and walls."}]}
                    _LOGGER.warning("No photo at %s after %s seconds, going on without it", where, STUCK_S)
                    driving.cancel()
                    await asyncio.gather(driving, return_exceptions=True)
                    await self.quietly_home()  # it takes the next trip from its dock
            finally:
                standing.cancel()
                if not driving.done():
                    driving.cancel()
                    await asyncio.gather(driving, return_exceptions=True)
            line.put_nowait(None)
            await asyncio.gather(looking, *self._saving, return_exceptions=True)
            self._saving.clear()
        finally:
            unsub()
            looking.cancel()
        missed = result.get("missed") or []
        if missed and not result.get("photos") and all(m.get("reason") == NO_PHOTO for m in missed):
            raise HomeAssistantError("The robot went there but took no photos. It holds only about ten, so it is probably full: delete some in the Matic app, or let AutoMatic delete its own under Configure > Rooms and places.")
        run["missed"] += [{"stop": rules.name_of(m), "why": m.get("message")} for m in missed]
        if error := result.get("error"):
            raise HomeAssistantError(error.get("message") or error.get("reason") or "The trip ended early")
        if rest:
            await self._trip(run, rest, phase)

    async def _drive(self, stops: list[dict[str, Any]]) -> dict[str, Any]:
        """Ask for the trip. For about a minute after Home Assistant starts the robot's map is still loading. An alarm can come in that minute, so wait for the map."""
        end = monotonic() + MAP_WAIT_S
        while True:
            try:
                answer = await self.hass.services.async_call(
                    MATIC, TRIP,
                    {"entity_id": self.config[CONF_ROBOT], "stops": stops, "full_resolution": True, "report_failures": True, "skip_cooldown": True},
                    blocking=True, return_response=True,
                )
            except HomeAssistantError as err:
                if err.translation_key != NO_MAP:
                    raise
            else:
                result = ((answer or {}).get("robots") or [{}])[0]
                if (result.get("error") or {}).get("reason") != NO_MAP or result.get("photos"):
                    return result
            if monotonic() >= end:
                raise HomeAssistantError("The robot's map has not loaded. Is the robot on and on your Wi-Fi? Try again in a few minutes.")
            await asyncio.sleep(MAP_RETRY_S)

    async def _fetch(self, url: str) -> bytes:
        """The photo from the robot integration's own signed link, on this server."""
        http = self.hass.http
        host = next((h for h in http.server_host or [] if h not in ("0.0.0.0", "::", "::0")), "127.0.0.1")
        base = f"{'https' if http.ssl_certificate else 'http'}://{f'[{host}]' if ':' in host else host}:{http.server_port}"
        signed = async_sign_path(self.hass, url, timedelta(minutes=2), use_content_user=True)
        async with asyncio.timeout(30), async_get_clientsession(self.hass, verify_ssl=False).get(base + signed) as answer:
            answer.raise_for_status()
            return await answer.read()

    async def _photo(self, run: dict[str, Any], event: dict[str, Any], phase: str) -> None:
        folder, data = self.root / run["id"], await self._fetch(event["url"])
        photo = {"stop": rules.name_of(event), "at": event["captured_at"], "phase": phase, "person": False, "moved": False, "note": "", "heading": event.get("heading")}
        photo["file"] = await self.hass.async_add_executor_job(store.keep, folder, len(run["photos"]) + 1, data)
        same = next((p for p in run["photos"] if (p["stop"], p["heading"]) == (photo["stop"], photo["heading"]) and photo["heading"] is not None), None)
        run["photos"].append(photo)
        self.publish()
        if same:  # same place, same direction: what is different was moving
            share = await self.hass.async_add_executor_job(store.changed, folder / "mid" / store.small(same['file']), folder / "mid" / store.small(photo['file']))
            photo["moved"] = share > store.CHANGED
        await self._ask(run, photo)
        await self.hass.async_add_executor_job(store.write, folder, run)
        self.publish()
        if photo.get("pet"):
            self._found(f"{photo['stop']}, {dt_util.now():%H:%M}: {photo['note'] or 'your pet is in the photo'}")
        if photo["person"]:
            await self.alert.person(photo["stop"], note=photo["note"], image=self.url(run["id"], "mid", photo["file"]), robot=True, sent=run["sent"] or run["kind"] == "check")

    async def _ask(self, run: dict[str, Any], photo: dict[str, Any]) -> None:
        """Your own AI Task, local or cloud. Without one the photo is simply kept."""
        if not (entity := self.config.get(CONF_AI)):
            return
        if run.get("ai_timeouts", 0) >= AI_TRIES:  # it hangs: the rest of the run does not wait for it
            photo["note"] = rules.NOT_CHECKED
            return
        pet = run["kind"] == "pet"
        try:
            # A model does not say the same every time. On real photos it missed one person in five, and never saw one in an empty room: ask again after a no.
            await self._ask_once(run, photo, entity, f"media-source://{DOMAIN}/{run['id']}/{photo['file']}", PET_QUESTION if pet else QUESTION, pet=pet)
            if pet and not photo["pet"]:  # also when it saw a person: the pet is often with them. Zoomed in, because it found a real dog there that it never saw in the whole photo.
                await self.hass.async_add_executor_job(store.zoom, self.root / run["id"], photo["file"])
                await self._ask_once(run, photo, entity, f"media-source://{DOMAIN}/{run['id']}/zoom/{photo['file']}", PET_CLOSER, pet=True)
            elif not pet and not photo["person"]:
                await self._ask_once(run, photo, entity, f"media-source://{DOMAIN}/{run['id']}/{photo['file']}", QUESTION, pet=False)
            if photo["person"] and run["kind"] == "check" and not run["sent"] and self.alarm_state() not in ("triggered", "pending"):
                await self._make_sure(run, photo, entity)
        except Exception as err:  # noqa: BLE001 - the photos go on without it
            if not photo["note"]:
                photo["note"] = rules.NOT_CHECKED
            if isinstance(err, TimeoutError):
                run["ai_timeouts"] = run.get("ai_timeouts", 0) + 1
            _LOGGER.warning("AI Task could not look at a photo: %r", err)

    async def _make_sure(self, run: dict[str, Any], photo: dict[str, Any], entity: str) -> None:
        """On a check nothing happened first, so one yes is not enough to wake someone. Only a clear second no takes it back: without an answer it stays a person."""
        again = {**photo, "person": False, "note": ""}
        await self._ask_once(run, again, entity, f"media-source://{DOMAIN}/{run['id']}/{photo['file']}", SURE, pet=False)
        if not again["person"] and not run["sent"]:  # an alarm in the meantime: the first yes counts
            photo |= {"person": False, "note": f"Probably nobody: {again['note'] or photo['note']}"[:120]}

    async def _ask_once(self, run: dict[str, Any], photo: dict[str, Any], entity: str, picture: str, question: str, *, pet: bool) -> None:
        async with asyncio.timeout(AI_S):
            answer = await self.hass.services.async_call(
                "ai_task", "generate_data",
                {
                    "task_name": "auto_matic", "entity_id": entity, "instructions": question, "structure": PET_STRUCTURE if pet else STRUCTURE,
                    "attachments": [{"media_content_id": picture, "media_content_type": "image/jpeg"}],
                },
                blocking=True, return_response=True,
            )
        found = answer["data"]  # type: ignore[index]
        if not photo["note"] or found.get("person") is True or (pet and found.get("pet") is True):  # a second "no" does not wipe what the first look saw
            photo["note"] = str(found.get("note") or "")[:120]
        run["ai_timeouts"] = 0  # a small model sometimes rambles until the time is up, that is not a hang
        photo["person"] = photo["person"] or found.get("person") is True
        if pet:
            photo["pet"] = found.get("pet") is True

    def url(self, run_id: str, size: str, name: str) -> str:
        return f"/api/{DOMAIN}/photo/{run_id}/{size}/{name}"

    async def judge(self, run_id: str, real: bool) -> None:
        for run in await self.hass.async_add_executor_job(store.runs, self.root, 500):
            if run["id"] == run_id:
                run["judged"] = "real" if real else "false_alarm"
                await self.hass.async_add_executor_job(store.write, self.root / run_id, run)
                self.publish()
                return
        raise HomeAssistantError("That run is gone")
