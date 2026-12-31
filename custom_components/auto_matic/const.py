"""Names and limits shared by AutoMatic."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "auto_matic"
PLATFORMS = [Platform.ALARM_CONTROL_PANEL, Platform.BUTTON, Platform.IMAGE, Platform.SENSOR]

# The only way this integration talks to the robot: public actions and one public event.
MATIC = "matic_robot"
TRIP = "run_photo_tour"
PHOTO_TAKEN = "matic_robot_photo_taken"

EVENT_PERSON = "auto_matic_person"
EVENT_FINISHED = "auto_matic_finished"
EVENT_PET = "auto_matic_pet"

CONF_ROBOT = "robot"
CONF_SPOTS = "spots"
CONF_ROOMS = "rooms"
CONF_HAZARDS = "hazards"
CONF_PHONES = "phones"
CONF_AI = "ai_task"
CONF_PERSON_SENSORS = "person_sensors"
CONF_PET_SENSORS = "pet_sensors"
CONF_PET_SPOTS = "pet_spots"
CONF_ALARM_MODE = "alarm_mode"
CONF_PANEL = "panel"
CONF_PEOPLE = "people"
CONF_AUTO_ARM = "auto_arm"
CONF_DOORS = "doors"
CONF_MOTION = "motion"
CONF_EXIT_S = "exit_delay"
CONF_ENTRY_S = "entry_delay"
CONF_OUTPUTS = "outputs"
CONF_SIREN = "person_alarm"
CONF_CODE = "code"
CONF_KEEP_DAYS = "keep_days"

ALARM_NONE, ALARM_BUILT_IN, ALARM_EXISTING = "none", "built_in", "existing"

DEFAULTS = {
    CONF_SPOTS: [], CONF_ROOMS: [], CONF_HAZARDS: [], CONF_PHONES: [], CONF_PERSON_SENSORS: [], CONF_PET_SENSORS: [], CONF_PET_SPOTS: [],
    CONF_ALARM_MODE: ALARM_NONE, CONF_PEOPLE: [], CONF_AUTO_ARM: False, CONF_DOORS: [], CONF_MOTION: [],
    CONF_EXIT_S: 60, CONF_ENTRY_S: 30, CONF_OUTPUTS: [], CONF_SIREN: False, CONF_KEEP_DAYS: 14,
}

MAX_PHOTOS = 12  # what the official trip accepts
TURNS = 4  # photos around one saved spot, a quarter turn apart
COUNTDOWN_S = 30  # person seen -> alarm, unless someone says "False alarm"
MUTE_S = 600  # after "False alarm"
EMPTY_S = 120  # everyone gone this long -> arm
RING_S = 300  # outputs stop after this; the panel goes back to how it was armed
MAX_MB = 500
