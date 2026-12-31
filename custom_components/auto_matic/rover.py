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

from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from . import rules, store
from .alert import Alert
from .const import (
    ALARM_BUILT_IN,
    ALARM_EXISTING,
    CONF_AI,
    CONF_ALARM_MODE,
    CONF_HAZARDS,
    CONF_KEEP_DAYS,
    CONF_PANEL,
    CONF_PET_SENSORS,
    CONF_PET_SPOTS,
    CONF_ROBOT,
    CONF_ROOMS,
    CONF_SPOTS,
    DEFAULTS,
    DOMAIN,
    EVENT_FINISHED,
    EVENT_PET,
    MATIC,
    MAX_MB,
    PHOTO_TAKEN,
    TRIP,
)

_LOGGER = logging.getLogger(__name__)
AI_S, AI_TRIES = 60, 2  # seconds for one photo, and how often it may run out of time in one run
QUESTION = (
    "This photo was taken by a small robot on the floor of a home. person: is a real human in it, or any part of one? "
    "People may stand, sit, or lie on a couch or bed, be far away and small, half hidden behind furniture, or show only legs, feet, an arm or a hand. "
    "Look at every couch, chair, doorway and dark corner. Not a person: pets, statues, toys, pictures, people on a TV, reflections, coats, empty shoes. "
    "note: at most 12 words about what you see."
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
PET_STRUCTURE = {**STRUCTURE, "pet": {"description": "A real animal is visible", "required": True, "selector": {"boolean": {}}}}


class Rover:
    """One robot on watch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.config: dict[str, Any] = {**DEFAULTS, **entry.data, **entry.options}
        self.root = Path(hass.config.path(DOMAIN))
        self.alert = Alert(self)
        self.state = "idle"
        self.run: dict[str, Any] | None = None
        self.panel: Any = None  # the built-in alarm, when that was chosen
        self.pet_last: tuple[str, datetime] | None = None  # shortcut: forgotten when Home Assistant restarts, read the recorder when that matters
        self._pet: asyncio.Future[str] | None = None  # set while the robot looks for the pet
        self._task: asyncio.Task | None = None
        self._listeners: set[Callable[[], None]] = set()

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

    async def find_pet(self) -> None:
        """The cameras first. The robot only leaves its dock when none of them sees the pet."""
        if self.running:
            raise HomeAssistantError("The robot is already out")
        if where := self.pet_now():
            self.hass.bus.async_fire(EVENT_PET, {"where": where, "note": "", "image": None, "by_robot": False})
            await self.alert.push("Find the pet", f"{where}: a camera sees it right now.")
            return
        self.start("pet", "Find the pet")

    async def _search(self, run: dict[str, Any]) -> None:
        """Trip after trip until a photo or a camera has the pet. Every trip that is not needed any more is ended."""
        trips = rules.search(self.config[CONF_PET_SPOTS], self.config[CONF_SPOTS], self.config[CONF_ROOMS], self.pet_last and self.pet_last[0])
        if not trips:
            raise HomeAssistantError("No spots or rooms are set up")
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
                            await self._quietly_home()
            run["pet"] = self._pet.result() if self._pet.done() else None
        finally:
            self._pet = None
        shown = next((p for p in reversed(run["photos"]) if p.get("pet")), None)
        text = rules.pet_summary(run["pet"], self.pet_where(), len(run["photos"]), looked=bool(self.config.get(CONF_AI)))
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
    def start(self, kind: str, what: str, *, first: str | None = None, minutes: int = 0, sent: bool = False) -> None:
        """kind: protocol, quick, patrol or pet. sent: a trigger did this, not a person's button."""
        if self.running:
            if not (sent and self.run and not self.run["sent"]):  # an alarm goes before a round someone asked for
                raise HomeAssistantError("The robot is already out")
            self._task.cancel()  # type: ignore[union-attr]
        now = dt_util.now()
        if self.run and now.strftime("%Y%m%d-%H%M%S") == self.run["id"]:
            now += timedelta(seconds=1)  # every run its own folder
        self.run = {
            "id": now.strftime("%Y%m%d-%H%M%S"), "started": now.isoformat(), "what": what, "kind": kind, "sent": sent, "first": first,
            "alarm": self.alarm_state(), "photos": [], "missed": [], "error": None, "judged": None,
        }
        self._task = self.entry.async_create_background_task(self.hass, self._go(self.run, minutes, self._task), "auto_matic run")

    async def stop(self) -> None:
        """Ends the run. Return to dock also ends the official trip."""
        self.alert.quiet()
        if not self.running:
            return
        self._task.cancel()  # type: ignore[union-attr]
        await asyncio.gather(self._task, return_exceptions=True)  # type: ignore[arg-type]

    async def _home(self) -> None:
        await self.hass.services.async_call("vacuum", "return_to_base", {"entity_id": self.config[CONF_ROBOT]}, blocking=True)

    def _hazard(self) -> str | None:
        return next((s.name for e in self.config[CONF_HAZARDS] if (s := self.hass.states.get(e)) and s.state == "on"), None)

    async def _go(self, run: dict[str, Any], minutes: int, before: asyncio.Task | None) -> None:
        folder, state = self.root / run["id"], "done"
        try:
            if before and not before.done():
                await asyncio.wait({before})
            if hazard := self._hazard():
                raise HomeAssistantError(f"It stays on its dock: {hazard}")
            if run["kind"] == "pet":
                await self._search(run)
                return
            stops = rules.order(self.config[CONF_SPOTS], self.config[CONF_ROOMS], run["first"])
            if not stops:
                raise HomeAssistantError("No spots or rooms are set up")
            self.publish("quick_look")
            await self._trip(run, stops, "quick")
            first = list({p["stop"]: p for p in reversed(run["photos"])}.values())[::-1]
            if await self.hass.async_add_executor_job(store.sheet, folder, first):
                await self.alert.push(run["what"], f"Quick look. {rules.summary(run['photos'], len(run['missed']), None, looked=bool(self.config.get(CONF_AI)))}", self.url(run["id"], "full", "areas.jpg"), urgent=run["sent"])
            if run["kind"] == "protocol":
                self.publish("closer_look")
                await self._trip(run, rules.closer(stops), "closer")
            end = monotonic() + minutes * 60
            while run["kind"] == "patrol" and monotonic() < end:
                self.publish("patrol")
                await self._trip(run, stops, "patrol")
        except asyncio.CancelledError:
            state = "stopped"
            await asyncio.shield(self._quietly_home())
            raise
        except HomeAssistantError as err:
            run["error"], state = str(err), "failed"
            await self.alert.push(run["what"], f"The robot could not look: {err}", urgent=run["sent"])
        except Exception:
            run["error"], state = "Unexpected error, see the log", "failed"
            _LOGGER.exception("Run failed")
            await self.alert.push(run["what"], "The robot could not finish: unexpected error, see the log.", urgent=run["sent"])
        finally:
            await asyncio.shield(self._finish(run, folder, state))

    async def _quietly_home(self) -> None:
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
            text = rules.pet_summary(run.get("pet"), self.pet_where(), len(run["photos"]), looked=bool(self.config.get(CONF_AI)))
        self.hass.bus.async_fire(EVENT_FINISHED, {"id": run["id"], "state": state, "summary": text, "photos": len(run["photos"])})
        if run["kind"] not in ("quick", "pet") and state == "done":
            await self.alert.push(run["what"], text, self.url(run["id"], "full", "areas.jpg") if run["photos"] else None)

    async def prune(self, _now=None) -> None:
        await self.hass.async_add_executor_job(store.prune, self.root, int(self.config[CONF_KEEP_DAYS]), MAX_MB)

    # ── one official photo trip ──
    async def _trip(self, run: dict[str, Any], stops: list[dict[str, Any]], phase: str) -> None:
        if hazard := self._hazard():
            raise HomeAssistantError(f"It stays on its dock: {hazard}")
        robot, line = self.config[CONF_ROBOT], asyncio.Queue()

        @callback
        def taken(event: Event) -> None:
            if event.data.get("entity_id") == robot:
                line.put_nowait(dict(event.data))

        async def look() -> None:
            while (photo := await line.get()) is not None:
                try:
                    await self._photo(run, photo, phase)
                except Exception as err:  # noqa: BLE001 - one bad photo must not end the trip
                    _LOGGER.warning("Photo skipped: %r", err)

        unsub, looking = self.hass.bus.async_listen(PHOTO_TAKEN, taken), self.hass.async_create_background_task(look(), "auto_matic photos")
        try:
            answer = await self.hass.services.async_call(
                MATIC, TRIP,
                {"entity_id": robot, "stops": stops, "full_resolution": True, "report_failures": True, "skip_cooldown": True},
                blocking=True, return_response=True,
            )
            line.put_nowait(None)
            await looking
        finally:
            unsub()
            looking.cancel()
        result = ((answer or {}).get("robots") or [{}])[0]
        run["missed"] += [{"stop": rules.name_of(m), "why": m.get("message")} for m in result.get("missed") or []]
        if error := result.get("error"):
            raise HomeAssistantError(error.get("message") or error.get("reason") or "The trip ended early")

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
            await self.alert.person(photo["stop"], note=photo["note"], image=self.url(run["id"], "mid", photo["file"]), robot=True, sent=run["sent"])

    async def _ask(self, run: dict[str, Any], photo: dict[str, Any]) -> None:
        """Your own AI Task, local or cloud. Without one the photo is simply kept."""
        if not (entity := self.config.get(CONF_AI)):
            return
        if run.get("ai_timeouts", 0) >= AI_TRIES:  # it hangs: the rest of the run does not wait for it
            photo["note"] = rules.NOT_CHECKED
            return
        pet = run["kind"] == "pet"
        try:
            async with asyncio.timeout(AI_S):
                answer = await self.hass.services.async_call(
                    "ai_task", "generate_data",
                    {
                        "task_name": "auto_matic", "entity_id": entity, "instructions": PET_QUESTION if pet else QUESTION, "structure": PET_STRUCTURE if pet else STRUCTURE,
                        "attachments": [{"media_content_id": f"media-source://{DOMAIN}/{run['id']}/{photo['file']}", "media_content_type": "image/jpeg"}],
                    },
                    blocking=True, return_response=True,
                )
            found = answer["data"]  # type: ignore[index]
            photo["person"], photo["note"] = found.get("person") is True, str(found.get("note") or "")[:120]
            if pet:
                photo["pet"] = found.get("pet") is True
        except Exception as err:  # noqa: BLE001 - the photos go on without it
            photo["note"] = rules.NOT_CHECKED
            if isinstance(err, TimeoutError):
                run["ai_timeouts"] = run.get("ai_timeouts", 0) + 1
            _LOGGER.warning("AI Task could not look at a photo: %r", err)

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
