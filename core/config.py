"""Shared application constants for AutoTyper."""

from __future__ import annotations

import sys

APP_NAME = "NotchType"
APP_VERSION = "1.1.7"
ORG_NAME = "NotchType"
PLUGIN_API_VERSION = 1

DEFAULT_SPEED_WPM = 95
MIN_SPEED_WPM = 20
MAX_SPEED_WPM = 300

DEFAULT_ERROR_RATE = 4
MIN_ERROR_RATE = 0
MAX_ERROR_RATE = 15

DEFAULT_START_DELAY = 3.0
MIN_START_DELAY = 0.0
MAX_START_DELAY = 10.0

DEFAULT_SPEED_RAMP_ENABLED = False
DEFAULT_SPEED_RAMP_WPM = 2
MIN_SPEED_RAMP_WPM = 1
MAX_SPEED_RAMP_WPM = 5
DEFAULT_SPEED_RAMP_INTERVAL = 40
MIN_SPEED_RAMP_INTERVAL = 5
MAX_SPEED_RAMP_INTERVAL = 3600

# Presets exposed through the Advanced -> MODE segmented control.
PRESETS = {
    "human": {"label": "Human", "wpm": 95, "error_rate": 4, "realism": True},
    "robot": {"label": "Robot", "wpm": 160, "error_rate": 0, "realism": False},
    "turbo": {"label": "Turbo Fast", "wpm": 280, "error_rate": 0, "realism": False},
}

# Plugin toggles that are mirrored by checkboxes in the Style section.
TOGGLE_CODE = "code"
TOGGLE_REALISM = "realism"


def platform_tag() -> str:
    """Return the short platform tag shown in the settings footer."""
    if sys.platform == "darwin":
        return "MAC"
    if sys.platform.startswith("win"):
        return "WIN"
    return "UNIX"
