"""What it is doing."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import RoverEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    add([Status(entry.runtime_data, "status")])


class Status(RoverEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["idle", "quick_look", "closer_look", "patrol", "find_pet", "done", "stopped", "failed"]  # noqa: RUF012

    @property
    def native_value(self) -> str:
        return self.rover.state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        run = self.rover.run or {}
        photos = run.get("photos", [])
        return {
            "run": run.get("id"), "what": run.get("what"), "photos": len(photos), "last_area": photos[-1]["stop"] if photos else None,
            "person": next((p["stop"] for p in photos if p["person"]), None), "error": run.get("error"), "alarm": self.rover.panel.entity_id if self.rover.panel else self.rover.config.get("panel"),
        }
