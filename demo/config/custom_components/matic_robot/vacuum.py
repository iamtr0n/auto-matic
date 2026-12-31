from homeassistant.components.vacuum import StateVacuumEntity, VacuumActivity, VacuumEntityFeature


async def async_setup_entry(hass, entry, add):
    add([Robot(entry.runtime_data)])


class Robot(StateVacuumEntity):
    _attr_name, _attr_unique_id, _attr_activity = "Demo robot", "demo_robot", VacuumActivity.DOCKED
    _attr_extra_state_attributes = {"rooms": {"room_1": "Living room", "room_2": "Kitchen", "room_3": "Hallway", "room_4": "Office"}}  # noqa: RUF012
    _attr_supported_features = VacuumEntityFeature.RETURN_HOME | VacuumEntityFeature.STATE

    def __init__(self, sim):
        self.sim, sim.changed = sim, self.changed

    def changed(self, state):
        self._attr_activity = VacuumActivity(state)
        self.async_write_ha_state()

    async def async_return_to_base(self, **kwargs):
        self.sim.home()
