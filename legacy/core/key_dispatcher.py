"""OS-abstracted keystroke emitter.

* Windows: native ``user32.SendInput`` via ctypes (Unicode + virtual keys).
* macOS:   ``pynput.keyboard.Controller`` backed by Quartz ``CGEvent``.

Every method raises :class:`DispatchError` with an actionable message when the
operating system refuses to deliver input.
"""

from __future__ import annotations

import ctypes
import sys
import time

from .config import APP_NAME


class DispatchError(RuntimeError):
    """Keystroke delivery failed (permissions, integrity level, ...)."""


class BaseDispatcher:
    def type_char(self, char: str) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def press_enter(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def press_backspace(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def clear_to_line_start(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def close(self) -> None:  # pragma: no cover - interface
        pass


# --------------------------------------------------------------------------- #
# Windows
# --------------------------------------------------------------------------- #

if sys.platform == "win32":
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004

    VK_BACK = 0x08
    VK_RETURN = 0x0D
    VK_SHIFT = 0x10
    VK_HOME = 0x24

    _user32 = None

    def _get_user32():
        global _user32
        if _user32 is None:
            lib = ctypes.WinDLL("user32", use_last_error=True)
            lib.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
            lib.SendInput.restype = wintypes.UINT
            _user32 = lib
        return _user32


def split_utf16_units(char: str) -> list[int]:
    """Return the UTF-16 code units Windows needs for one Unicode character."""
    data = char.encode("utf-16-le", "surrogatepass")
    return [int.from_bytes(data[i : i + 2], "little") for i in range(0, len(data), 2)]


class WindowsDispatcher(BaseDispatcher):
    """Unicode keyboard events through user32.SendInput (no pynput needed)."""

    def __init__(self) -> None:
        if sys.platform != "win32":  # pragma: no cover - platform guard
            raise DispatchError("WindowsDispatcher is only available on Windows.")
        if ctypes.sizeof(INPUT) not in (28, 40):  # pragma: no cover - ABI guard
            raise DispatchError("Unexpected Windows INPUT structure size; cannot send input safely.")
        self._user32 = _get_user32()

    def _key(self, vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
        item = INPUT()
        item.type = INPUT_KEYBOARD
        item.ki = _KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        return item

    def _send(self, inputs: list[INPUT]) -> None:
        if not inputs:
            return
        array = (INPUT * len(inputs))(*inputs)
        sent = self._user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
        if sent != len(inputs):
            err = ctypes.get_last_error()
            if err == 5:  # ERROR_ACCESS_DENIED
                hint = " Windows blocked input to a higher-privilege window - try running AutoTyper as administrator."
            elif err == 0:
                hint = " Another app may have blocked input injection."
            else:
                hint = ""
            raise DispatchError(f"Windows SendInput failed (error {err}).{hint}")

    def type_char(self, char: str) -> None:
        if char in "\r\n":
            self.press_enter()
            return
        if char == "\t":
            for _ in range(4):
                self.type_char(" ")
            return
        events: list[INPUT] = []
        for unit in split_utf16_units(char):
            events.append(self._key(scan=unit, flags=KEYEVENTF_UNICODE))
            events.append(self._key(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        self._send(events)

    def press_enter(self) -> None:
        self._send([self._key(vk=VK_RETURN), self._key(vk=VK_RETURN, flags=KEYEVENTF_KEYUP)])

    def press_backspace(self) -> None:
        self._send([self._key(vk=VK_BACK), self._key(vk=VK_BACK, flags=KEYEVENTF_KEYUP)])

    def clear_to_line_start(self) -> None:
        # Shift+Home selects any indentation the editor inserted after Enter.
        self._send(
            [
                self._key(vk=VK_SHIFT),
                self._key(vk=VK_HOME, flags=KEYEVENTF_EXTENDEDKEY),
                self._key(vk=VK_HOME, flags=KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP),
                self._key(vk=VK_SHIFT, flags=KEYEVENTF_KEYUP),
            ]
        )


# --------------------------------------------------------------------------- #
# macOS
# --------------------------------------------------------------------------- #


class MacDispatcher(BaseDispatcher):
    """Quartz CGEvent keystrokes via pynput's keyboard Controller."""

    def __init__(self) -> None:
        if sys.platform != "darwin":  # pragma: no cover - platform guard
            raise DispatchError("MacDispatcher is only available on macOS.")
        try:
            from pynput.keyboard import Controller, Key  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on macOS runtime
            raise DispatchError(f"Could not initialise macOS keyboard control: {exc}") from exc
        self._Controller = Controller
        self._Key = Key
        self._kb = Controller()

    def _guard(self, action, *args):
        try:
            action(*args)
        except Exception as exc:  # pragma: no cover - macOS only
            raise DispatchError(
                "macOS refused to send keystrokes. Open System Settings -> Privacy & Security -> "
                f"Accessibility and enable {APP_NAME}, then try again. ({exc})"
            ) from exc

    def type_char(self, char: str) -> None:
        if char in "\r\n":
            self.press_enter()
            return
        if char == "\t":
            for _ in range(4):
                self.type_char(" ")
            return
        self._guard(self._kb.type, char)

    def press_enter(self) -> None:
        key = self._Key.enter
        self._guard(self._kb.press, key)
        self._guard(self._kb.release, key)

    def press_backspace(self) -> None:
        key = self._Key.backspace
        self._guard(self._kb.press, key)
        self._guard(self._kb.release, key)

    def clear_to_line_start(self) -> None:
        # Cmd+Shift+Left selects the auto-inserted indentation on the new line.
        key = self._Key
        try:
            with self._kb.pressed(key.cmd):
                with self._kb.pressed(key.shift):
                    self._kb.press(key.left)
                    self._kb.release(key.left)
        except Exception as exc:  # pragma: no cover - macOS only
            raise DispatchError(
                "macOS refused to send keystrokes. Check System Settings -> Privacy & Security -> "
                f"Accessibility for {APP_NAME}. ({exc})"
            ) from exc


def create_dispatcher() -> BaseDispatcher:
    if sys.platform == "win32":
        return WindowsDispatcher()
    if sys.platform == "darwin":
        return MacDispatcher()
    raise DispatchError("AutoTyper keystroke simulation is supported on Windows and macOS only.")
