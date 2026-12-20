"""Non-blocking typing engine.

:class:`TypingWorker` is a ``QThread`` that turns text into real OS keystrokes.
The UI thread stays completely free, so STOP / Esc interrupts a run within one
poll slice (<= 5 ms).

Pure helpers at the top (delay, sanitising, typo eligibility, QWERTY map) are
imported by the unit tests without touching Qt widgets or the OS.
"""

from __future__ import annotations

import datetime
import random
import threading
import time
from typing import Callable

from PySide6.QtCore import QThread, Signal

from .config import (
    DEFAULT_ERROR_RATE,
    DEFAULT_SPEED_RAMP_ENABLED,
    DEFAULT_SPEED_RAMP_INTERVAL,
    DEFAULT_SPEED_RAMP_WPM,
    DEFAULT_SPEED_WPM,
    MAX_ERROR_RATE,
    MAX_SPEED_RAMP_INTERVAL,
    MAX_SPEED_RAMP_WPM,
    MAX_SPEED_WPM,
    MIN_ERROR_RATE,
    MIN_SPEED_RAMP_INTERVAL,
    MIN_SPEED_RAMP_WPM,
    MIN_SPEED_WPM,
    PLUGIN_API_VERSION,
)
from .key_dispatcher import BaseDispatcher, DispatchError
from .plugin_manager import ActivePlugin, PluginPipeline

# Timing constants (seconds)
TYPING_DELAY_FLOOR = 0.005
MAX_CHAR_DELAY = 1.6
POLL_SLICE = 0.005
CODE_ENTER_SETTLE = 0.035


def estimate_base_delay(wpm: float) -> float:
    """Seconds between keystrokes at *wpm* (5 characters = one word)."""
    wpm = max(float(MIN_SPEED_WPM), min(float(MAX_SPEED_WPM), float(wpm)))
    return 60.0 / (wpm * 5.0)


def sanitize_text(text: str) -> str:
    """Normalise line endings and expand tabs to four spaces."""
    if not text:
        return ""
    return str(text).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")


def is_typo_eligible(char: str) -> bool:
    """Typos are only ever injected for ASCII letters and digits."""
    return isinstance(char, str) and len(char) == 1 and char.isascii() and char.isalnum()


# QWERTY physical neighbours used for realistic "fat finger" mistakes.
QWERTY_NEIGHBORS: dict[str, str] = {
    "a": "qwsz",
    "b": "vghn",
    "c": "xdfv",
    "d": "serfcx",
    "e": "wsdr",
    "f": "dgrtcv",
    "g": "fhtybv",
    "h": "gjyubn",
    "i": "uojk",
    "j": "hukinm",
    "k": "jilom",
    "l": "kop",
    "m": "njk",
    "n": "bhjm",
    "o": "ipkl",
    "p": "ol",
    "q": "wa",
    "r": "etdf",
    "s": "awedxz",
    "t": "ryfg",
    "u": "yihj",
    "v": "cfgb",
    "w": "qeas",
    "x": "zsdc",
    "y": "tuhg",
    "z": "asx",
    "0": "9",
    "1": "2",
    "2": "13",
    "3": "24",
    "4": "35",
    "5": "46",
    "6": "57",
    "7": "68",
    "8": "79",
    "9": "80",
}


def typo_replacement(char: str, rng: random.Random) -> str:
    """Return a plausible neighbouring key for *char* (or *char* unchanged).

    Letters keep their capitalisation; digits are only swapped with digits.
    Non-ASCII or non-alphanumeric characters are never altered.
    """
    if not is_typo_eligible(char):
        return char
    lower = char.lower()
    raw_neighbors = QWERTY_NEIGHBORS.get(lower, "")
    if lower.isdigit():
        candidates = [n for n in raw_neighbors if n.isdigit()]
        if not candidates:
            candidates = [d for d in "0123456789" if d != lower]
    else:
        candidates = [n for n in raw_neighbors if n.isalpha()]
        if not candidates:
            candidates = [c for c in "abcdefghijklmnopqrstuvwxyz" if c != lower]
    if not candidates:
        return char
    replacement = rng.choice(candidates)
    if char.isupper():
        replacement = replacement.upper()
    return replacement


def next_ramp_delay(interval_sec: int, rng: random.Random) -> float:
    """Return a randomized delay in seconds before the next WPM boost."""
    ceiling = float(max(1, int(interval_sec)))
    floor = max(1.0, ceiling * 0.5)
    return rng.uniform(floor, ceiling)


class TypingWorker(QThread):
    """Types ``text`` into whatever window currently has keyboard focus."""

    progressChanged = Signal(int)  # 0..100
    wpmChanged = Signal(int)  # current live WPM when auto-boost toggles on/off
    pluginFailed = Signal(list)  # list[str] of non-fatal plugin error messages
    dispatchFailed = Signal(str)  # fatal OS input error
    runFinished = Signal(bool, int, int)  # completed, chars_typed, total_chars

    def __init__(
        self,
        text: str,
        *,
        wpm: int = DEFAULT_SPEED_WPM,
        error_rate: int = DEFAULT_ERROR_RATE,
        realism: bool = True,
        speed_ramp_enabled: bool = DEFAULT_SPEED_RAMP_ENABLED,
        speed_ramp_wpm: int = DEFAULT_SPEED_RAMP_WPM,
        speed_ramp_interval_sec: int = DEFAULT_SPEED_RAMP_INTERVAL,
        plugins: list[ActivePlugin] | None = None,
        clipboard: str = "",
        seed: int | None = None,
        dispatcher_factory: Callable[[], BaseDispatcher] | None = None,
        now: datetime.datetime | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.raw_text = text or ""
        self.wpm = max(MIN_SPEED_WPM, min(MAX_SPEED_WPM, int(wpm)))
        self.error_rate = max(MIN_ERROR_RATE, min(MAX_ERROR_RATE, int(error_rate)))
        self.realism = bool(realism)
        self.speed_ramp_enabled = bool(speed_ramp_enabled)
        self.speed_ramp_wpm = max(
            MIN_SPEED_RAMP_WPM, min(MAX_SPEED_RAMP_WPM, int(speed_ramp_wpm))
        )
        self.speed_ramp_interval_sec = max(
            MIN_SPEED_RAMP_INTERVAL,
            min(MAX_SPEED_RAMP_INTERVAL, int(speed_ramp_interval_sec)),
        )
        self.plugins = list(plugins or [])
        self.clipboard = clipboard or ""
        self.seed = seed
        self._dispatcher_factory = dispatcher_factory
        self._now = now
        self._stop = threading.Event()
        self._last_percent = -1
        self.typed_chars = 0
        self.total_chars = 0
        self.final_text = ""
        self.plugin_errors: list[str] = []

    # -- public control -------------------------------------------------------

    def request_stop(self) -> None:
        """Cancel typing immediately (thread-safe, < 10 ms interruption)."""
        self._stop.set()

    @property
    def stop_requested(self) -> bool:
        return self._stop.is_set()

    # -- internal helpers -----------------------------------------------------

    def _wait(self, seconds: float) -> bool:
        """Sleep *seconds* in small slices. Returns False if stop was requested."""
        if seconds <= 0:
            return not self._stop.is_set()
        if self._stop.wait(seconds):
            return False
        return not self._stop.is_set()

    def _report(self, typed: int, total: int) -> None:
        percent = 100 if total <= 0 else min(100, max(0, int(typed * 100 / total)))
        if percent != self._last_percent:
            self._last_percent = percent
            self.progressChanged.emit(percent)

    def _emit_plugin_errors(self, errors: list[str]) -> None:
        fresh = [e for e in errors if e not in self.plugin_errors]
        if fresh:
            self.plugin_errors.extend(fresh)
            self.pluginFailed.emit(fresh)

    def _compute_delay(
        self,
        char: str,
        index: int,
        text: str,
        pipeline: PluginPipeline,
        context: dict,
        base: float,
    ) -> float:
        if self.realism:
            # Humans accelerate through familiar chunks and slow on digraphs.
            jitter = self._rng.lognormvariate(0.0, 0.26)
            jitter = max(0.55, min(1.85, jitter))
            delay = base * jitter
        else:
            delay = base
        extra = pipeline.keystroke_delay(char, index, text, context)
        delay += extra
        return max(TYPING_DELAY_FLOOR, min(MAX_CHAR_DELAY, delay))

    def _make_dispatcher(self) -> BaseDispatcher:
        if self._dispatcher_factory is not None:
            return self._dispatcher_factory()
        from .key_dispatcher import create_dispatcher

        return create_dispatcher()

    # -- QThread entry point --------------------------------------------------

    def run(self) -> None:  # noqa: C901 - linear pipeline reads best in one place
        try:
            self._run()
        except BaseException as exc:  # noqa: BLE001 - never let a worker crash the app
            self.dispatchFailed.emit(f"Typing stopped unexpectedly: {exc}")
            try:
                self.runFinished.emit(False, self.typed_chars, self.total_chars)
            except RuntimeError:
                pass

    def _run(self) -> None:
        if self.seed is None:
            self.seed = random.SystemRandom().randrange(1 << 30)
        self._rng = random.Random(self.seed)

        self._report(0, 1)

        # 1. Plugin text transforms (placeholders, normalisation).
        pipeline = PluginPipeline(self.plugins)
        context: dict = {
            "clipboard": self.clipboard,
            "now": self._now or datetime.datetime.now(),
            "code_mode": False,
            "realism": self.realism,
            "wpm": self.wpm,
            "error_rate": self.error_rate,
            "seed": self.seed,
            "plugin_api": PLUGIN_API_VERSION,
        }
        text = sanitize_text(self.raw_text)
        try:
            text, context = pipeline.transform(text, context)
        except BaseException as exc:  # noqa: BLE001 - defensive
            self._emit_plugin_errors([f"Plugin transform failed: {exc}"])
        text = sanitize_text(text if isinstance(text, str) else "")
        self._emit_plugin_errors(pipeline.drain_errors())
        self.final_text = text
        code_mode = bool(pipeline.code_mode)

        total = len(text)
        self.total_chars = total
        self.typed_chars = 0
        self._last_percent = -1
        self._report(0, total)

        if total == 0:
            self.runFinished.emit(True, 0, 0)
            return

        if self._stop.is_set():
            self.runFinished.emit(False, 0, total)
            return

        # 2. Create the OS dispatcher.
        try:
            dispatcher = self._make_dispatcher()
        except DispatchError as exc:
            self.dispatchFailed.emit(str(exc))
            self.runFinished.emit(False, 0, total)
            return
        except Exception as exc:  # noqa: BLE001
            self.dispatchFailed.emit(f"Could not start the keystroke engine: {exc}")
            self.runFinished.emit(False, 0, total)
            return

        initial_wpm = self.wpm
        current_wpm = initial_wpm
        boosted_wpm = min(MAX_SPEED_WPM, initial_wpm + self.speed_ramp_wpm)
        boost_active = False
        base = estimate_base_delay(current_wpm)
        rng = self._rng
        error_probability = max(0, min(MAX_ERROR_RATE, self.error_rate)) / 100.0
        interval_sec = float(self.speed_ramp_interval_sec)
        next_toggle_at: float | None = None
        if self.speed_ramp_enabled and boosted_wpm > initial_wpm:
            next_toggle_at = time.monotonic() + interval_sec

        i = 0
        typed = 0
        try:
            while i < total:
                if self._stop.is_set():
                    break
                if next_toggle_at is not None and time.monotonic() >= next_toggle_at:
                    boost_active = not boost_active
                    current_wpm = boosted_wpm if boost_active else initial_wpm
                    base = estimate_base_delay(current_wpm)
                    context["wpm"] = current_wpm
                    self.wpmChanged.emit(current_wpm)
                    next_toggle_at = time.monotonic() + interval_sec
                char = text[i]
                delay = self._compute_delay(char, i, text, pipeline, context, base)
                if not self._wait(delay):
                    break

                if char == "\n" and code_mode:
                    # Enter, wait for the editor to auto-indent, select the
                    # auto-inserted indentation, delete it, then type the exact
                    # leading spaces the real next line needs.
                    dispatcher.press_enter()
                    i += 1
                    typed += 1
                    self.typed_chars = typed
                    self._report(typed, total)
                    if not self._wait(CODE_ENTER_SETTLE):
                        break
                    dispatcher.clear_to_line_start()
                    dispatcher.press_backspace()
                    j = i
                    while j < total and text[j] == " ":
                        if self._stop.is_set():
                            break
                        dispatcher.type_char(" ")
                        j += 1
                        typed += 1
                    i = j
                    self.typed_chars = typed
                    self._report(typed, total)
                    self._emit_plugin_errors(pipeline.drain_errors())
                    continue

                # Optional realistic typo + backspace correction.
                if (
                    error_probability > 0.0
                    and is_typo_eligible(char)
                    and rng.random() < error_probability
                ):
                    wrong = typo_replacement(char, rng)
                    if wrong != char:
                        dispatcher.type_char(wrong)
                        if not self._wait(rng.uniform(0.05, 0.11)):
                            break
                        dispatcher.press_backspace()
                        if not self._wait(rng.uniform(0.035, 0.07)):
                            break

                dispatcher.type_char(char)
                i += 1
                typed += 1
                self.typed_chars = typed
                self._report(typed, total)
                errors = pipeline.drain_errors()
                if errors:
                    self._emit_plugin_errors(errors)

            self._emit_plugin_errors(pipeline.drain_errors())
        except DispatchError as exc:
            self._emit_plugin_errors(pipeline.drain_errors())
            self.dispatchFailed.emit(str(exc))
            self.runFinished.emit(False, typed, total)
            return
        finally:
            try:
                dispatcher.close()
            except Exception:  # noqa: BLE001
                pass

        completed = typed >= total and not self._stop.is_set()
        if completed:
            self._report(total, total)
        self.runFinished.emit(completed, typed, total)
