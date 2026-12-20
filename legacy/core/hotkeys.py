"""Global F8 (start) / Esc (stop) hotkeys through ``pynput``.

``pynput`` is imported lazily so unit tests never start OS-wide listeners.
Key auto-repeat is filtered: holding F8 fires once, holding Esc fires once.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class HotkeyListener(QObject):
    """Bridges global keyboard events from pynput's thread to Qt signals."""

    startRequested = Signal()
    stopRequested = Signal()
    errorOccurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._listener = None
        self._pressed: set[str] = set()
        self._warned = False

    @property
    def running(self) -> bool:
        return self._listener is not None

    @staticmethod
    def _token(key) -> str | None:
        name = getattr(key, "name", None)
        if name == "f8":
            return "f8"
        if name == "esc":
            return "esc"
        return None

    def _on_press(self, key) -> None:
        token = self._token(key)
        if token is None or token in self._pressed:
            return
        self._pressed.add(token)
        if token == "f8":
            self.startRequested.emit()
        elif token == "esc":
            self.stopRequested.emit()

    def _on_release(self, key) -> None:
        token = self._token(key)
        if token is not None:
            self._pressed.discard(token)

    def start(self) -> bool:
        if self._listener is not None:
            return True
        try:
            from pynput import keyboard  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on environment
            self._emit_error(f"Global hotkeys (F8 / Esc) are unavailable: {exc}")
            return False
        try:
            listener = keyboard.Listener(
                on_press=self._on_press,
                on_release=self._on_release,
            )
            listener.daemon = True
            listener.start()
        except Exception as exc:  # pragma: no cover - macOS permission failures
            self._emit_error(
                f"Global hotkeys (F8 / Esc) could not start: {exc}. "
                "On macOS allow Input Monitoring / Accessibility for AutoTyper."
            )
            return False
        self._listener = listener
        return True

    def _emit_error(self, message: str) -> None:
        if not self._warned:
            self._warned = True
            self.errorOccurred.emit(message)

    def stop(self) -> None:
        listener, self._listener = self._listener, None
        self._pressed.clear()
        if listener is None:
            return
        try:
            listener.stop()
        except Exception:  # pragma: no cover - listener already dead
            pass
        try:
            listener.join(timeout=0.4)
        except Exception:  # pragma: no cover
            pass
