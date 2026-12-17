"""Entry point for AutoTyper (NotchType)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _reexec_in_venv_if_needed() -> None:
    """If launched with a system Python missing PySide6, relaunch using local .venv."""
    if getattr(sys, "frozen", False):
        return
    try:
        import PySide6  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    root = Path(__file__).resolve().parent
    candidates = [
        root / ".venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python",
    ]
    current = Path(sys.executable).resolve()
    for venv_python in candidates:
        if venv_python.exists() and venv_python.resolve() != current:
            raise SystemExit(
                subprocess.call([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]])
            )


_reexec_in_venv_if_needed()

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.config import APP_NAME, APP_VERSION, ORG_NAME, TOGGLE_CODE, TOGGLE_REALISM
from core.hotkeys import HotkeyListener
from core.paths import plugin_state_file, plugins_dir, settings_file
from core.plugin_manager import PluginManager
from core.settings import SettingsStore
from core.single_instance import SingleInstance
from ui.notch_window import NotchWindow
from ui.theme import APP_QSS, app_icon, tray_icon


def main() -> int:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NotchType.App")
        except Exception:
            pass

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(ORG_NAME)
    app.setQuitOnLastWindowClosed(False)
    icon = app_icon()
    app.setWindowIcon(icon)
    app.setStyleSheet(APP_QSS)

    guard = SingleInstance(parent=app)
    if not guard.acquire():
        return 0

    store = SettingsStore(settings_file())
    settings = store.load()

    plugin_manager = PluginManager(plugins_dir(), plugin_state_file(), parent=app)
    plugin_manager.load_all()
    plugin_manager.set_toggle_state(TOGGLE_REALISM, settings.realism)
    plugin_manager.set_toggle_state(TOGGLE_CODE, settings.code)

    hotkeys = HotkeyListener(parent=app)
    window = NotchWindow(
        settings=settings,
        settings_store=store,
        plugin_manager=plugin_manager,
        hotkey_listener=hotkeys,
    )
    window.setWindowIcon(icon)

    guard.activationRequested.connect(window.restore_from_tray)
    window.quitRequested.connect(app.quit)

    tray: QSystemTrayIcon | None = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(tray_icon(), app)
        tray.setToolTip(f"{APP_NAME} · F8 Start / Esc Stop")

        menu = QMenu()
        show_action = QAction("Show / Restore Notch", menu)
        show_action.triggered.connect(window.restore_from_tray)

        recenter_action = QAction("Recenter at Top", menu)
        recenter_action.triggered.connect(window.recenter_window)

        plugins_action = QAction("Open Plugins Folder", menu)
        plugins_action.triggered.connect(window.open_plugins_folder)

        quit_action = QAction("Quit NotchType", menu)
        quit_action.triggered.connect(app.quit)

        menu.addAction(show_action)
        menu.addAction(recenter_action)
        menu.addAction(plugins_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        tray.setContextMenu(menu)

        def _on_tray_activated(reason: QSystemTrayIcon.ActivationReason) -> None:
            if reason in (
                QSystemTrayIcon.ActivationReason.Trigger,
                QSystemTrayIcon.ActivationReason.DoubleClick,
            ):
                window.restore_from_tray()

        tray.activated.connect(_on_tray_activated)
        tray.show()

    def _cleanup() -> None:
        window.shutdown()
        hotkeys.stop()
        if tray is not None:
            tray.hide()
        guard.close()

    app.aboutToQuit.connect(_cleanup)

    hotkeys.start()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
