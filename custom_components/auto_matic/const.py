"""Names and limits shared by AutoMatic."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "auto_matic"
DRIVE = f"{DOMAIN}_drive"  # where the one Drive lives in hass.data
PLATFORMS = [Platform.ALARM_CONTROL_PANEL, Platform.BUTTON, Platform.IMAGE, Platform.SENSOR]

# The only way this integration talks to the robot: public actions and one public event.
MATIC = "matic_robot"
TRIP = "run_photo_tour"
MATIC_IN_HACS = "https://my.home-assistant.io/redirect/hacs_repository/?owner=ProspectOre&repository=matic-home-assistant&category=integration"
SAVE_PLACE = "save_photo_viewpoint"
FORGET_PLACE = "delete_photo_viewpoint"
ASIDE = {" · 2": 40, " · 3": -40}  # the extra views of a place that looks at a couch or bed: how the names end, degrees to the left
MINE = "AutoMatic "  # how the spots it saves itself start: "AutoMatic Kitchen"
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
CONF_NAME = "name"  # with CONF_USE only on the page that teaches a place, never stored
CONF_USE = "use"
CONF_PHOTOS = "photos"  # a yes that is passed on to the Matic integration, never stored
CONF_ROOM_SPOTS = "room_spots"  # may it save a spot in each room
CONF_CLEAR = "clear_robot"  # may it delete its own photos from the robot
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
CONF_CHECKS = "checks"
CONF_NIGHT_AT = "night_at"
CONF_EVERY_H = "away_every"
CONF_TELL = "checks_tell"

USE_ALWAYS, USE_PET = "always", "pet"
CHECK_NIGHT, CHECK_AWAY = "night", "away"
TELL_ODD, TELL_ALWAYS = "odd", "always"
ALARM_NONE, ALARM_BUILT_IN, ALARM_EXISTING = "none", "built_in", "existing"

DEFAULTS = {
    CONF_ROOM_SPOTS: False, CONF_CLEAR: True, CONF_SPOTS: [], CONF_ROOMS: [], CONF_HAZARDS: [], CONF_PHONES: [], CONF_PERSON_SENSORS: [], CONF_PET_SENSORS: [], CONF_PET_SPOTS: [],
    CONF_ALARM_MODE: ALARM_NONE, CONF_PEOPLE: [], CONF_AUTO_ARM: False, CONF_DOORS: [], CONF_MOTION: [],
    CONF_EXIT_S: 60, CONF_ENTRY_S: 30, CONF_OUTPUTS: [], CONF_SIREN: False, CONF_KEEP_DAYS: 14,
    CONF_CHECKS: [], CONF_NIGHT_AT: "02:30:00", CONF_EVERY_H: 4, CONF_TELL: TELL_ODD,
}

MAX_PHOTOS = 12  # what the official trip accepts
TURNS = 4  # the most photos around one place that the official trip takes
SIDES = 3  # enough to see all round: the camera sees more than a third of a circle
COUNTDOWN_S = 30  # person seen -> alarm, unless someone says "False alarm"
MUTE_S = 600  # after "False alarm"
EMPTY_S = 120  # everyone gone this long -> arm
RING_S = 300  # outputs stop after this; the panel goes back to how it was armed
MAX_MB = 500
