"""A small alarm for homes that have none: doors, motion, and who is home.

It is a convenience, not a certified alarm. It only works while Home Assistant and its sensors do.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from collections.abc import Callable

from homeassistant.components.alarm_control_panel import AlarmControlPanelEntity, AlarmControlPanelEntityFeature, CodeFormat
from homeassistant.components.alarm_control_panel import AlarmControlPanelState as State
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.start import async_at_started

from .const import (
    ALARM_BUILT_IN,
    CONF_ALARM_MODE,
    CONF_AUTO_ARM,
    CONF_CODE,
    CONF_DOORS,
    CONF_ENTRY_S,
    CONF_EXIT_S,
    CONF_MOTION,
    CONF_OUTPUTS,
    CONF_PEOPLE,
    EMPTY_S,
    RING_S,
)
from .entity import RoverEntity
from .rules import presence

_LOGGER = logging.getLogger(__name__)
ARMED = (State.ARMED_AWAY, State.ARMED_HOME)
SWITCH_S = 10  # a siren that does not answer must not hold up the others


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    if entry.runtime_data.config[CONF_ALARM_MODE] == ALARM_BUILT_IN:
        add([Panel(entry.runtime_data, "alarm")])


class Panel(RoverEntity, AlarmControlPanelEntity, RestoreEntity):
    _attr_supported_features = AlarmControlPanelEntityFeature.ARM_AWAY | AlarmControlPanelEntityFeature.ARM_HOME | AlarmControlPanelEntityFeature.TRIGGER
    _attr_code_arm_required = False

    def __init__(self, rover, key: str) -> None:
        super().__init__(rover, key)
        self._attr_alarm_state = State.DISARMED
        self._code: str | None = rover.config.get(CONF_CODE) or None
        if self._code:
            self._attr_code_format = CodeFormat.NUMBER if self._code.isdigit() else CodeFormat.TEXT
        self._auto = False
        self._armed = State.ARMED_AWAY  # how it was armed
        self._back = State.DISARMED  # where it goes after ringing
        self._leaving = False  # somebody was home since it last armed by itself
        self._timer: Callable[[], None] | None = None
        self._empty: Callable[[], None] | None = None
        self._on: list[str] = []  # what the alarm switched on and has not switched off yet
        self._door: dict[str, str] = {}  # last known state, so a dropout does not hide an opening

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.rover.panel = self
        config = self.rover.config
        self._leaving = self._someone_home()
        if last := await self.async_get_last_state():
            # Armed stays armed over a restart, an entry delay starts again, and a ringing alarm goes back to what it was before.
            how = State.ARMED_HOME if State.ARMED_HOME in (last.state, last.attributes.get("armed_as")) else State.ARMED_AWAY
            rang_disarmed = last.state == State.TRIGGERED and last.attributes.get("after_ringing") == State.DISARMED
            if last.state != State.DISARMED and last.state in {str(s) for s in State} and not rang_disarmed:
                self._attr_alarm_state = self._armed = how
                self._auto = bool(last.attributes.get("armed_by_presence"))
            if last.state == State.PENDING:
                self._attr_alarm_state = State.PENDING
                self._ring_in(config[CONF_ENTRY_S], "Not disarmed in time", None)
            self._leaving |= bool(last.attributes.get("arms_when_empty"))
            self._on = list(last.attributes.get("switched_on") or [])
        # A siren that was on when Home Assistant stopped is switched off as soon as its integration is there.
        self.async_on_remove(async_at_started(self.hass, self._started))
        self._door = {d: s.state for d in config[CONF_DOORS] if (s := self.hass.states.get(d))}
        if sensors := [*config[CONF_DOORS], *config[CONF_MOTION]]:
            self.async_on_remove(async_track_state_change_event(self.hass, sensors, self._sensor))
        if config[CONF_AUTO_ARM] and config[CONF_PEOPLE]:
            self.async_on_remove(async_track_state_change_event(self.hass, config[CONF_PEOPLE], self._person))
            self._presence()
        self.async_on_remove(self._stop_timers)

    async def async_will_remove_from_hass(self) -> None:
        self._attr_alarm_state = State.DISARMED  # the next one restores the state that was saved before this
        await self._outputs(False)

    async def _started(self, _hass: HomeAssistant) -> None:
        if self._attr_alarm_state != State.TRIGGERED:
            await self._outputs(False)

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            "armed_as": str(self._armed), "armed_by_presence": self._auto, "after_ringing": str(self._back),
            "arms_when_empty": self._leaving, "switched_on": list(self._on),
        }

    # ── buttons ──
    def _check(self, code: str | None) -> None:
        if self._code and not hmac.compare_digest(self._code.encode(), (code or "").encode()):
            raise ServiceValidationError("Wrong code")

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        self._check(code)
        await self._disarm()

    def _check_arm(self, code: str | None) -> None:
        """Arming must not be a way around the code."""
        if self._attr_alarm_state in (State.TRIGGERED, State.PENDING):
            raise ServiceValidationError("Disarm it first")
        if self._attr_alarm_state in ARMED:
            self._check(code)

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        self._check_arm(code)
        await self._arm(State.ARMED_AWAY, self.rover.config[CONF_EXIT_S])

    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        self._check_arm(code)
        await self._arm(State.ARMED_HOME, 0)

    async def async_alarm_trigger(self, code: str | None = None) -> None:
        await self._ring("Alarm", None)

    # ── states ──
    @callback
    def _set(self, state: State) -> None:
        self._stop_timer()
        self._attr_alarm_state = state
        self.async_write_ha_state()
        self.rover.publish()

    @callback
    def _stop_timer(self) -> None:
        if self._timer:
            self._timer()
            self._timer = None

    @callback
    def _stop_timers(self) -> None:
        self._stop_timer()
        if self._empty:
            self._empty()
            self._empty = None

    async def _arm(self, how: State, wait: float, *, auto: bool = False) -> None:
        self._armed, self._auto = how, auto
        if wait:
            self._set(State.ARMING)
            self._timer = async_call_later(self.hass, wait, callback(lambda _now: self._set(how)))
        else:
            self._set(how)

    async def _disarm(self) -> None:
        self._auto = False
        self._set(State.DISARMED)
        self.rover.alert.quiet()
        await self._outputs(False)
        if self.rover.running and self.rover.run["sent"]:
            self.rover.entry.async_create_task(self.hass, self.rover.stop())  # it may first drive back to its clean

    async def _ring(self, what: str, first: str | None) -> None:
        if self._attr_alarm_state == State.TRIGGERED:
            return
        self._back = State.DISARMED if self._attr_alarm_state == State.DISARMED else self._armed
        self._set(State.TRIGGERED)
        self._timer = async_call_later(self.hass, RING_S, self._rung)
        try:
            self.rover.start("protocol", what, first=first, sent=True)
        except Exception as err:  # noqa: BLE001 - already out: the alarm rings all the same
            _LOGGER.info("No new run: %s", err)
        silent, _ = await asyncio.gather(self._outputs(True), self.rover.alert.push("ALARM", what, tag="auto_matic_alarm", urgent=True))
        if silent and self._attr_alarm_state == State.TRIGGERED:
            await self.rover.alert.push("ALARM: not everything turned on", f"No answer from {', '.join(silent)}.", tag="auto_matic_failed", urgent=True)

    async def _rung(self, _now) -> None:
        self._timer = None
        if self._attr_alarm_state == State.TRIGGERED:
            self._set(self._back)
        await self._outputs(False)

    async def _switch(self, entity: str, on: bool) -> bool:
        try:
            async with asyncio.timeout(SWITCH_S):
                await self.hass.services.async_call("homeassistant", "turn_on" if on else "turn_off", {"entity_id": entity}, blocking=True)
        except Exception as err:  # noqa: BLE001 - the other sirens still have to go
            _LOGGER.error("%s did not turn %s: %r", entity, "on" if on else "off", err)
            return False
        return True

    async def _turn_on(self, entity: str) -> bool:
        there = (state := self.hass.states.get(entity)) is not None and state.state != "unavailable"
        done = await self._switch(entity, True)
        if self._attr_alarm_state != State.TRIGGERED:  # disarmed while this one was still starting
            await self._switch(entity, False)
        return there and done

    async def _outputs(self, on: bool) -> list[str]:
        """Sirens, lights or switches, all at once. Only what the alarm turned on is turned off again. Returns those that did not answer."""
        if on:
            targets = [e for e in self.rover.config[CONF_OUTPUTS] if e in self._on or not (s := self.hass.states.get(e)) or s.state != "on"]
            self._on = list({*self._on, *targets})
        else:
            targets = list(self._on)
        if not targets:
            return []
        self.async_write_ha_state()
        done = await asyncio.gather(*(self._turn_on(e) if on else self._switch(e, False) for e in targets))
        failed = [e for e, ok in zip(targets, done, strict=True) if not ok]
        if not on and self._attr_alarm_state != State.TRIGGERED:
            self._on = failed  # tried again the next time
            self.async_write_ha_state()
            if failed:
                await self.rover.alert.push("Still on?", f"Could not switch off {', '.join(failed)}. Please check.", tag="auto_matic_failed", urgent=True)
        return failed

    # ── what happens in the house ──
    @callback
    def _sensor(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if not new:
            return
        door = new.entity_id in self.rover.config[CONF_DOORS]
        before = self._door.get(new.entity_id) if door else old.state if old else None
        if door and new.state in ("on", "off"):
            self._door[new.entity_id] = new.state
        if (before, new.state) != ("off", "on"):
            return
        if self._attr_alarm_state not in ARMED or (self._attr_alarm_state == State.ARMED_HOME and not door):
            return
        if not door and self.rover.out():  # that is the robot itself on its round. Doors still count, and it looks for people anyway
            return
        what, first = f"{new.name} {'opened' if door else 'noticed something'}", self.rover.area_of(new.entity_id)
        if wait := self.rover.config[CONF_ENTRY_S]:
            self._set(State.PENDING)
            self._ring_in(wait, what, first)
        else:
            self.hass.async_create_task(self._ring(what, first))

    @callback
    def _ring_in(self, wait: float, what: str, first: str | None) -> None:
        async def ring(_now) -> None:
            self._timer = None
            await self._ring(what, first)

        self._timer = async_call_later(self.hass, wait, ring)

    def _anyone_home(self) -> bool:
        """It must not arm the house around someone."""
        return self.rover.anyone_home()

    def _someone_home(self) -> bool:
        return any((s := self.hass.states.get(p)) and s.state == "home" for p in self.rover.config[CONF_PEOPLE])

    @callback
    def _person(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if not old or not new or old.state != new.state:  # a phone also reports when only its position changed
            self._presence()

    @callback
    def _presence(self) -> None:
        if self._anyone_home():
            if self._empty:
                self._empty()
                self._empty = None
            if self._someone_home():
                self._leaving = True
                if presence(self._attr_alarm_state, True, auto_armed=self._auto):
                    self.hass.async_create_task(self._disarm())
        elif self._leaving and not self._empty:  # once per departure: disarmed from outside stays disarmed
            self._empty = async_call_later(self.hass, EMPTY_S, self._left)

    async def _left(self, _now) -> None:
        self._empty = None
        if self._anyone_home():
            return
        self._leaving = False
        if presence(self._attr_alarm_state, False, auto_armed=self._auto):
            await self._arm(State.ARMED_AWAY, 0, auto=True)
        self.async_write_ha_state()
