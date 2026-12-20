"""macOS Accessibility permission helpers.

Windows needs no permission for ``SendInput`` (aside from UIPI, i.e. typing
into an elevated window from a non-elevated process).  On macOS the app must
be trusted for Accessibility before Quartz keystrokes or global hotkey events
are delivered.  These helpers are safe to import everywhere; on non-macOS
platforms they report "trusted" so callers need no platform branches.
"""

from __future__ import annotations

import subprocess
import sys

ACCESSIBILITY_PANE = "accessibility"
INPUT_MONITORING_PANE = "listenEvent"

_ACCESSIBILITY_URL = (
    "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
)
_INPUT_MONITORING_URL = (
    "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"
)


def needs_permission() -> bool:
    """True only on macOS, where Accessibility consent is mandatory."""
    return sys.platform == "darwin"


def is_trusted(prompt: bool = False) -> bool:
    """Return True when the process may post synthetic keyboard events.

    On macOS with ``prompt=True`` the system shows its standard Accessibility
    prompt the first time the app asks.  Always returns True off macOS.
    """
    if sys.platform != "darwin":
        return True
    try:
        import ctypes

        cf = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        appserv = ctypes.CDLL(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        )
        if prompt:
            try:
                cf.CFDictionaryCreate.restype = ctypes.c_void_p
                cf.CFDictionaryCreate.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                    ctypes.POINTER(ctypes.c_void_p),
                    ctypes.c_long,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                ]
                cf.CFRelease.argtypes = [ctypes.c_void_p]
                key = ctypes.c_void_p.in_dll(appserv, "kAXTrustedCheckOptionPrompt")
                val = ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue")
                keys = (ctypes.c_void_p * 1)(key.value)
                vals = (ctypes.c_void_p * 1)(val.value)
                options = cf.CFDictionaryCreate(
                    None,
                    ctypes.cast(keys, ctypes.POINTER(ctypes.c_void_p)),
                    ctypes.cast(vals, ctypes.POINTER(ctypes.c_void_p)),
                    1,
                    None,
                    None,
                )
                appserv.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
                appserv.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
                trusted = bool(appserv.AXIsProcessTrustedWithOptions(options))
                if options:
                    cf.CFRelease(options)
                return trusted
            except Exception:
                pass
        appserv.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(appserv.AXIsProcessTrusted())
    except Exception:
        return False


def open_privacy_settings(pane: str = ACCESSIBILITY_PANE) -> bool:
    """Open the relevant macOS Privacy & Security settings pane."""
    if sys.platform != "darwin":
        return False
    url = _INPUT_MONITORING_URL if pane == INPUT_MONITORING_PANE else _ACCESSIBILITY_URL
    try:
        subprocess.Popen(["open", url])
        return True
    except Exception:
        return False


def permission_help() -> str:
    """Short user-facing guidance shown in the warning bar."""
    return (
        "macOS blocked synthetic typing. Open System Settings -> Privacy & Security -> "
        "Accessibility and switch ON AutoTyper, then try again."
    )


def describe_status() -> str:
    """Human-readable one-liner used by the UI warning bar."""
    if not needs_permission():
        return "Input permissions ready."
    if is_trusted(prompt=False):
        return "Accessibility permission granted."
    return permission_help()
