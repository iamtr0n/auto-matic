class RobotControls:
    def __init__(self, hass, entry, _robot):
        self.hass, self.sim = hass, entry.runtime_data

    async def async_take_photo(self):
        self.hass.async_create_background_task(self.sim.snap(), "demo photo")
