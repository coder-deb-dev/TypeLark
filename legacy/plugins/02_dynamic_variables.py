"""Dynamic Variables - expand smart placeholders right before typing.

Supported placeholders (case-insensitive, optional inner spaces):

    {{date}}       current date as YYYY-MM-DD
    {{time}}       current time as HH:MM (24 hour)
    {{day}}        English weekday, e.g. Wednesday
    {{clipboard}}  clipboard text captured when typing starts
    {{rand4}}      random four-digit code, 0000-9999
"""

import random
import re

NAME = "Dynamic Variables"
DESCRIPTION = "Expands {{date}}, {{time}}, {{day}}, {{clipboard}}, {{rand4}}"
VERSION = "1.0.0"
DEFAULT_ENABLED = True

_PLACEHOLDER = re.compile(r"\{\{\s*(date|time|day|clipboard|rand4)\s*\}\}", re.IGNORECASE)
_WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def _random_four_digits(context):
    fixed = context.get("rand4")
    if fixed is not None:
        digits = "".join(ch for ch in str(fixed) if ch.isdigit())
        if digits:
            return digits[-4:].rjust(4, "0")
    return "{:04d}".format(random.SystemRandom().randrange(10000))


def transform_text(text, context):
    """Replace known placeholders in a single pass."""
    now = context.get("now")
    if now is None:
        import datetime

        now = datetime.datetime.now()
    clipboard = context.get("clipboard", "") or ""

    def replace(match):
        token = match.group(1).lower()
        if token == "date":
            return now.strftime("%Y-%m-%d")
        if token == "time":
            return now.strftime("%H:%M")
        if token == "day":
            return _WEEKDAYS[now.weekday()]
        if token == "clipboard":
            return clipboard
        return _random_four_digits(context)

    return _PLACEHOLDER.sub(replace, text)


def on_keystroke(char, index, text, context):
    return None
