"""A person was seen: one alert with their picture and, if you chose that, the alarm 30 s later unless someone says no."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from time import monotonic
from typing import TYPE_CHECKING, Any

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import Event

from .const import CONF_PHONES, CONF_SIREN, COUNTDOWN_S, DOMAIN, EVENT_PERSON, MUTE_S
from .http import allowed
from .rules import reaction

if TYPE_CHECKING:
    from .rover import Rover

_LOGGER = logging.getLogger(__name__)
NO, NOW = "AUTO_MATIC_FALSE_ALARM", "AUTO_MATIC_SOUND_ALARM"
AGAIN_S = 60


class Alert:
    """Phones, buttons and the countdown."""

    def __init__(self, rover: Rover) -> None:
        self.rover = rover
        self._count: asyncio.Task | None = None
        self.counting = self._ringing = self._hushed = False
        self._muted = self._told = float("-inf")

    async def push(self, title: str, message: str, image: str | None = None, *, tag: str = DOMAIN, buttons: tuple[str, ...] = (), urgent: bool = False) -> None:
        """One dead phone must not stop the others."""
        hass = self.rover.hass
        data: dict[str, Any] = {"tag": tag, "group": DOMAIN}
        if image:
            data["image"] = async_sign_path(hass, image, timedelta(days=1), use_content_user=True)
        if urgent:
            data |= {"push": {"interruption-level": "time-sensitive"}, "priority": "high", "ttl": 0}
        if buttons:
            data["actions"] = [{"action": b, "title": "False alarm" if b == NO else "Sound alarm now", "destructive": b == NOW} for b in buttons]
        for phone in self.rover.config[CONF_PHONES]:
            try:
                await hass.services.async_call("notify", phone.removeprefix("notify."), {"title": title, "message": message, "data": data}, blocking=True)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("Notification to %s failed: %s", phone, err)

    async def person(self, where: str, *, note: str = "", image: str | None = None, robot: bool = False, sent: bool = False) -> None:
        alarm, now = self.rover.alarm_state(), monotonic()
        plan = reaction(alarm, siren=self.rover.config[CONF_SIREN] and self.rover.can_ring, sent=sent)
        self.rover.hass.bus.async_fire(EVENT_PERSON, {"where": where, "note": note, "image": image, "alarm": alarm, "by_robot": robot})
        if plan is None or self.counting or now - self._told < AGAIN_S:
            return
        if plan == "count" and now < self._muted:  # the alert still comes, only the countdown does not
            plan = "tell"
        self._told = now
        text = f"{where}. {note}".strip()
        if plan == "count":
            self.counting = True
            self._count = self.rover.entry.async_create_background_task(self.rover.hass, self._countdown(text, image), "auto_matic countdown")
        else:
            await self.push("Person seen", text, image, tag="auto_matic_person", buttons=(NOW,) if self.rover.can_ring and alarm != "triggered" else (), urgent=True)

    async def _countdown(self, text: str, image: str | None) -> None:
        end = monotonic() + COUNTDOWN_S  # from the sighting, not from the slowest phone
        await self.push("Person seen", f"{text} The alarm sounds in {COUNTDOWN_S} seconds.", image, tag="auto_matic_person", buttons=(NO, NOW), urgent=True)
        await asyncio.sleep(max(0, end - monotonic()))
        self.counting = False  # from here on "False alarm" is too late
        await self.ring()

    async def ring(self) -> None:
        self._ringing, self._hushed = True, False
        try:
            rang = await self.rover.ring()
        finally:
            self._ringing = False
        if not rang and not self._hushed:  # disarmed in the meantime is not a failure
            await self.push("ALARM FAILED", "The alarm did not sound. Check the house now.", tag="auto_matic_failed", urgent=True)

    def quiet(self, *, mute: bool = False) -> None:
        if mute:
            self._muted = monotonic() + MUTE_S
        self._hushed = True
        if self.counting:
            self.counting = False
            self._count.cancel()  # type: ignore[union-attr]

    async def pressed(self, event: Event) -> None:
        action = event.data.get("action")
        if action not in (NO, NOW):
            return
        if event.context.user_id:  # any phone with a login can send this event
            user = await self.rover.hass.auth.async_get_user(event.context.user_id)
            if user is None or not allowed(self.rover.hass, user, POLICY_CONTROL):
                _LOGGER.warning("Alert button ignored: this user may not control AutoMatic")
                return
        if action == NO and self.counting:
            self.quiet(mute=True)
            await self.push("Alarm stopped", f"Marked as a false alarm. The house stays armed. For {MUTE_S // 60} minutes a person is reported without a countdown.", tag="auto_matic_person")
        elif action == NO and (self._ringing or self.rover.alarm_state() in ("triggered", "pending")):
            await self.push("Too late to stop it here", "The alarm was already started. Disarm it to stop it.", tag="auto_matic_person", urgent=True)
        elif action == NOW and self.rover.can_ring:
            self.quiet()
            await self.ring()
