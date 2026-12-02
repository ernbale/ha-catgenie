"""Constants for the CatGenie integration."""

from __future__ import annotations

import logging
from enum import IntEnum

DOMAIN = "catgenie"
LOGGER = logging.getLogger(__package__)
MANUFACTURER = "PetNovations"

DEFAULT_BASE_URL = "https://iot.petnovations.com"

# Polling
DEFAULT_SCAN_INTERVAL = 30  # seconds, configurable in the options
FAST_SCAN_INTERVAL = 10  # while a cycle is running
STATISTICS_INTERVAL = 300  # seconds between visit-history fetches
STATISTICS_DAYS = 7  # history window asked from the cloud

# Config entry data. CONF_TOKEN ("token") holds the refresh token, the same key
# used by kclif9/hasscatgenie, so an existing entry keeps working.
CONF_PHONE = "phone"
CONF_SIGNING_SECRET = "signing_secret"
CONF_BASE_URL = "base_url"
CONF_SCAN_INTERVAL = "scan_interval"


class CleaningState(IntEnum):
    """Operation 'state' values (CLEANING_STATE_VALUES in the app)."""

    IDLE = 0
    PLAY = 1
    SUSPENDED = 2
    RESUMED = 3
    ABORT = 4
    PLAY_SPECIAL = 129


STATE_NAMES = {
    CleaningState.IDLE: "idle",
    CleaningState.PLAY: "cleaning",
    CleaningState.SUSPENDED: "paused",
    CleaningState.RESUMED: "cleaning",
    CleaningState.ABORT: "cancelled",
    CleaningState.PLAY_SPECIAL: "special_cleaning",
}

ACTIVE_STATES = {
    CleaningState.PLAY,
    CleaningState.SUSPENDED,
    CleaningState.RESUMED,
    CleaningState.PLAY_SPECIAL,
}

# operationStatus.progress: 255 means "no cycle running"
PROGRESS_NONE = 255

# Cleaning mode select options. "automatic" and "manual" keep the option
# names of kclif9/hasscatgenie so existing automations still match.
MODE_AUTOMATIC = "automatic"  # cat activation: configuration.mode 0
MODE_SCHEDULED = "scheduled"  # time activation: configuration.mode 1
MODE_MANUAL = "manual"  # configuration.manual 1

# Ranges from the app's settings screens
VOLUME_MIN, VOLUME_MAX = 1, 7
CAT_DELAY_MIN, CAT_DELAY_MAX = 300, 1800  # seconds
AUTO_LOCK_MAX, AUTO_LOCK_STEP = 1800, 300  # seconds, 0 = off
CAT_SENSE_MIN, CAT_SENSE_MAX = 1, 100
MAX_SCHEDULE_ENTRIES = 8
LOW_WASHES_LEFT = 30  # app: LOW_CLEANING_LEFT

DEVICE_TYPE_GENIE = 0
