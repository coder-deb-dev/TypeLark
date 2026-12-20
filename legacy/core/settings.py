"""Persistent user settings backed by an INI file in the app-data folder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings

from .config import (
    DEFAULT_ERROR_RATE,
    DEFAULT_SPEED_RAMP_ENABLED,
    DEFAULT_SPEED_RAMP_INTERVAL,
    DEFAULT_SPEED_RAMP_WPM,
    DEFAULT_SPEED_WPM,
    DEFAULT_START_DELAY,
    MAX_ERROR_RATE,
    MAX_SPEED_RAMP_INTERVAL,
    MAX_SPEED_RAMP_WPM,
    MAX_SPEED_WPM,
    MAX_START_DELAY,
    MIN_ERROR_RATE,
    MIN_SPEED_RAMP_INTERVAL,
    MIN_SPEED_RAMP_WPM,
    MIN_SPEED_WPM,
    MIN_START_DELAY,
)


DEFAULT_NOTCH_COLOR = "#0A0A0C"


@dataclass
class Settings:
    wpm: int = DEFAULT_SPEED_WPM
    error_rate: int = DEFAULT_ERROR_RATE
    realism: bool = True
    code: bool = True
    start_delay: float = DEFAULT_START_DELAY
    notch_color: str = DEFAULT_NOTCH_COLOR
    speed_ramp_enabled: bool = DEFAULT_SPEED_RAMP_ENABLED
    speed_ramp_wpm: int = DEFAULT_SPEED_RAMP_WPM
    speed_ramp_interval_sec: int = DEFAULT_SPEED_RAMP_INTERVAL


def _clean_hex_color(value, fallback: str = DEFAULT_NOTCH_COLOR) -> str:
    if not isinstance(value, str):
        return fallback
    s = value.strip()
    if len(s) == 7 and s.startswith("#"):
        try:
            int(s[1:], 16)
            return s.upper()
        except ValueError:
            return fallback
    return fallback


def _clamp(value, lo, hi, fallback):
    try:
        value = type(fallback)(value)
    except (TypeError, ValueError):
        return fallback
    return max(lo, min(hi, value))


def _as_bool(value, fallback: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return fallback


class SettingsStore:
    """Loads and saves :class:`Settings` with range clamping."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._qs = QSettings(str(self.path), QSettings.Format.IniFormat)

    def load(self) -> Settings:
        qs = self._qs
        return Settings(
            wpm=_clamp(qs.value("typing/wpm", DEFAULT_SPEED_WPM), MIN_SPEED_WPM, MAX_SPEED_WPM, DEFAULT_SPEED_WPM),
            error_rate=_clamp(
                qs.value("typing/error_rate", DEFAULT_ERROR_RATE),
                MIN_ERROR_RATE,
                MAX_ERROR_RATE,
                DEFAULT_ERROR_RATE,
            ),
            realism=_as_bool(qs.value("style/realism", True), True),
            code=_as_bool(qs.value("style/code", True), True),
            start_delay=_clamp(
                qs.value("typing/start_delay", DEFAULT_START_DELAY),
                MIN_START_DELAY,
                MAX_START_DELAY,
                DEFAULT_START_DELAY,
            ),
            notch_color=_clean_hex_color(
                qs.value("style/notch_color", DEFAULT_NOTCH_COLOR),
                DEFAULT_NOTCH_COLOR,
            ),
            speed_ramp_enabled=_as_bool(
                qs.value("typing/speed_ramp_enabled", DEFAULT_SPEED_RAMP_ENABLED),
                DEFAULT_SPEED_RAMP_ENABLED,
            ),
            speed_ramp_wpm=_clamp(
                qs.value("typing/speed_ramp_wpm", DEFAULT_SPEED_RAMP_WPM),
                MIN_SPEED_RAMP_WPM,
                MAX_SPEED_RAMP_WPM,
                DEFAULT_SPEED_RAMP_WPM,
            ),
            speed_ramp_interval_sec=_clamp(
                qs.value("typing/speed_ramp_interval_sec", DEFAULT_SPEED_RAMP_INTERVAL),
                MIN_SPEED_RAMP_INTERVAL,
                MAX_SPEED_RAMP_INTERVAL,
                DEFAULT_SPEED_RAMP_INTERVAL,
            ),
        )

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        qs = self._qs
        qs.setValue("typing/wpm", int(settings.wpm))
        qs.setValue("typing/error_rate", int(settings.error_rate))
        qs.setValue("style/realism", bool(settings.realism))
        qs.setValue("style/code", bool(settings.code))
        qs.setValue("typing/start_delay", float(settings.start_delay))
        qs.setValue("style/notch_color", _clean_hex_color(settings.notch_color))
        qs.setValue("typing/speed_ramp_enabled", bool(settings.speed_ramp_enabled))
        qs.setValue("typing/speed_ramp_wpm", int(settings.speed_ramp_wpm))
        qs.setValue("typing/speed_ramp_interval_sec", int(settings.speed_ramp_interval_sec))
        qs.sync()
