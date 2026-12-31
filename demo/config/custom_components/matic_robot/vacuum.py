from homeassistant.components.vacuum import StateVacuumEntity, VacuumActivity, VacuumEntityFeature


async def async_setup_platform(hass, config, add, info=None):
    add([Robot()])


class Robot(StateVacuumEntity):
    _attr_name, _attr_unique_id, _attr_activity = "Demo robot", "demo_robot", VacuumActivity.DOCKED
    _attr_extra_state_attributes = {"rooms": {"1": "Living room", "2": "Kitchen", "3": "Hallway", "4": "Office"}}  # noqa: RUF012
    _attr_supported_features = VacuumEntityFeature.RETURN_HOME | VacuumEntityFeature.STATE

    async def async_return_to_base(self, **kwargs):
        self.async_write_ha_state()
