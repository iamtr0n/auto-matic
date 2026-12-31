"""Something happens while the robot cleans: pause the clean, look, and go on with it.

The official photo trip refuses a robot that is cleaning or paused. But that integration does keep a paused clean while the robot is
sent somewhere, and Resume goes on with it. So here every stop is visited one by one: drive there, one photo per side, next stop.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import AsyncIterator
from time import monotonic
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from . import matic
from .const import CONF_ROBOT, DOMAIN, DRIVE, MATIC
from .drive import MIN_BATTERY, turned

if TYPE_CHECKING:
    from .rover import Rover

_LOGGER = logging.getLogger(__name__)
PAUSE_S, RESUME_S, ROLL_S, POLL_S = 15, 10, 1, 0.25  # it says "paused" up to five seconds after it stopped
CONNECT_S = 180  # after a restart of Home Assistant
OFF_RAD = 0.3  # it sometimes parks without the last turn


class Ended(HomeAssistantError):
    """The clean that waited is over, and so is the round."""


class Clean:
    """The clean that waits while the robot looks."""

    def __init__(self, rover: Rover) -> None:
        self.rover = rover
        self.held: dict[str, Any] | None = None  # where it stopped, and whether it was cleaning
        self._went = False  # sent somewhere since the pause: then it says "cleaning" while it only drives
        self._file: Store = Store(rover.hass, 1, f"{DOMAIN}.clean")
        self._back: asyncio.Task | None = None

    async def load(self) -> None:
        self.held = await self._file.async_load() or None

    async def _keep(self, held: dict[str, Any] | None) -> None:
        self.held, self._went = held, self._went and held is not None
        await self._file.async_save(held or {})

    @property
    def _drive(self) -> Any:
        return self.rover.hass.data[DRIVE]

    async def _vacuum(self, action: str, **data: Any) -> None:
        await self.rover.hass.services.async_call("vacuum", action, {"entity_id": self.rover.config[CONF_ROBOT], **data}, blocking=True)

    async def _until(self, doing: str, seconds: float) -> bool:
        end = monotonic() + seconds
        while self._drive.link.doing() != doing:
            if monotonic() > end:
                return False
            await asyncio.sleep(POLL_S)
        return True

    def busy(self) -> bool:
        state = self.rover.hass.states.get(self.rover.config[CONF_ROBOT])
        return state is not None and state.state in ("cleaning", "paused")

    async def hold(self) -> None:
        """Written down before it is paused, so a restart in between cannot leave it standing there."""
        await self._stay()
        if self.held or not self.busy():  # held: the run before this one paused it
            return
        link = self._drive.link
        if matic.photos_off(self.rover.hass, link.robot):
            raise HomeAssistantError("Photos are off for this robot. Turn them on under Configure, Rooms and places")
        if (battery := link.battery()) is not None and battery < MIN_BATTERY:
            raise HomeAssistantError("It is cleaning and its battery is too low to go and look")
        pose, cleaning = link.pose(), link.doing() == "cleaning"
        await self._keep({"resume": cleaning} | ({"x": pose.x, "y": pose.y} if pose else {}))
        if not cleaning:
            return
        try:
            await self._vacuum("pause")
            if not await self._until("paused", PAUSE_S):
                raise HomeAssistantError("It did not pause its clean")
        except HomeAssistantError:
            await self._keep(None)
            raise
        await asyncio.sleep(ROLL_S)
        if pose := link.pose():
            await self._keep({"resume": True, "x": pose.x, "y": pose.y})

    async def look(self, stop: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        """One stop, its photos one by one, in the form of that integration's own photo event."""
        drive = self._drive
        link, spot = drive.link, None
        if link.doing() in ("returning", "docked"):  # in the app, by a voice assistant, or its battery is low
            await self._keep(None)
            raise Ended("The robot was sent home, so it stopped looking")
        self._went = True
        if name := stop.get("viewpoint"):
            spot = await link.visit(name)
        else:
            await self.rover.hass.services.async_call(MATIC, "go_to_room", {"entity_id": link.robot, "room": stop["room"]}, blocking=True)
        await drive.arrive((spot.x, spot.y) if spot else None)
        first = spot.heading if spot else (link.pose().heading or 0.0)
        seen = False
        for turn in range(sides := stop.get("look_around", 1)):
            heading = first + turn * math.tau / sides
            if turned(heading, link.pose().heading or 0.0) > OFF_RAD:
                try:
                    await drive.face(heading, lambda: None)
                except HomeAssistantError as err:  # one photo the wrong way is better than none
                    _LOGGER.info("%s: %s", name or stop["room"], err)
                    if turn:
                        return
            before = (link.photo() or {}).get("id")
            await drive.photo()
            if (photo := link.photo()) and photo["id"] != before:
                seen = True
                yield {**{k: stop[k] for k in ("viewpoint", "room") if k in stop}, "url": photo["url"], "captured_at": photo["at"], "photo_id": photo["id"], "heading": round(math.degrees(heading)) % 360}

        if not seen:
            raise HomeAssistantError("No photo came back from there")

    async def _stay(self) -> None:
        if self._back and not self._back.done():
            self._back.cancel()
            await asyncio.gather(self._back, return_exceptions=True)

    async def go_back(self) -> None:
        """Goes on when whoever waits for it is stopped. Only a new run or "Send home" ends it."""
        if self.held:
            self._back = self.rover.hass.async_create_background_task(self._carry_on(), f"{DOMAIN} back to its clean")
            await asyncio.wait({self._back})

    async def _carry_on(self) -> None:
        """Back to where the clean stopped, then go on with it. When that fails: home, and say so."""
        if not (held := self.held):
            return
        try:
            link = self._drive.link
            if not self._went and not await self._until("paused", PAUSE_S) and link.doing() == "cleaning":  # someone else let it go on
                return await self._keep(None)
            if hazard := self.rover.hazard():
                raise HomeAssistantError(hazard)
            if link.doing() == "docked":
                raise HomeAssistantError("it ended in the meantime")
            if "x" in held:
                try:
                    await self._drive.send(held["x"], held["y"])
                    await self._drive.arrive()
                except HomeAssistantError as err:  # the robot finds its own way
                    _LOGGER.info("Not back at the exact place: %s", err)
            if not await self._until("paused", PAUSE_S):
                raise HomeAssistantError("it ended in the meantime")
            for _ in range(2 if held["resume"] else 0):  # never vacuum.start: without a paused clean that starts the whole floor
                await self._vacuum("send_command", command="resume")
                if await self._until("cleaning", RESUME_S):
                    break
            else:
                if held["resume"]:
                    raise HomeAssistantError("it did not go on")
            await self._keep(None)
        except Exception as err:  # noqa: BLE001 - never leave it standing there
            _LOGGER.warning("The clean was not finished: %r", err)
            await self._keep(None)
            await self.rover.quietly_home()
            await self.rover.alert.push("Clean not finished", f"The robot goes to its dock: {matic.words(err)}")

    async def drop(self) -> None:
        """Someone sent it home: that ends the clean too."""
        await self._stay()
        await self._keep(None)

    async def after_restart(self) -> None:
        """Home Assistant stopped while a clean was waiting."""
        if not self.held:
            return
        end = monotonic() + CONNECT_S
        while monotonic() < end:
            try:
                if self._drive.link.pose():
                    break
            except Exception as err:  # noqa: BLE001 - still connecting
                _LOGGER.debug("Waiting for the robot: %r", err)
            await asyncio.sleep(2)
        if not self.rover.running:  # otherwise that run lets it go on
            await self.go_back()
