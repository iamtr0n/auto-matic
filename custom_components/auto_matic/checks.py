"""Rounds the robot makes by itself, just to see that all is well: at night, and now and then while nobody is home."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change, async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import CHECK_AWAY, CHECK_NIGHT, CONF_CHECKS, CONF_EVERY_H, CONF_NIGHT_AT, CONF_PEOPLE, CONF_ROBOT, DEFAULTS

if TYPE_CHECKING:
    from .rover import Rover

_LOGGER = logging.getLogger(__name__)
AWAY = "Check while you are out"


class Checks:
    def __init__(self, rover: Rover) -> None:
        self.rover = rover
        self._since: datetime | None = None  # nobody home since then, or since the last check

    @callback
    def start(self) -> Callable[[], None]:
        hass, config = self.rover.hass, self.rover.config
        subs: list[Callable[[], None]] = []
        if CHECK_NIGHT in config[CONF_CHECKS]:
            at = dt_util.parse_time(str(config[CONF_NIGHT_AT])) or dt_util.parse_time(DEFAULTS[CONF_NIGHT_AT])  # emptied
            subs.append(async_track_time_change(hass, self._night, at.hour, at.minute, 0))
        if CHECK_AWAY in config[CONF_CHECKS] and config[CONF_PEOPLE]:
            subs += [async_track_time_interval(hass, self._away, timedelta(minutes=1)), async_track_state_change_event(hass, config[CONF_PEOPLE], self._away)]

        @callback
        def stop() -> None:
            for sub in subs:
                sub()

        return stop

    @callback
    def _go(self, what: str) -> bool:
        """Only from its dock, and never in the middle of something. A clean, a round or an alarm goes first."""
        rover = self.rover
        state = rover.hass.states.get(rover.config[CONF_ROBOT])
        if rover.running or rover.alert.counting or rover.alarm_state() in ("triggered", "pending", "arming") or not state or state.state != "docked":
            _LOGGER.info("%s: not now", what)
            return False
        rover.start("check", what)
        return True

    @callback
    def _night(self, _now: datetime) -> None:
        self._go("Night check")

    @callback
    def _away(self, _event: object) -> None:
        rover, now = self.rover, dt_util.utcnow()
        if rover.anyone_home():
            self._since = None
            if rover.running and rover.run and rover.run["what"] == AWAY:
                rover.entry.async_create_task(rover.hass, rover.stop())
            return
        self._since = self._since or now
        if now - self._since >= timedelta(hours=rover.config[CONF_EVERY_H]) and self._go(AWAY):
            self._since = now
