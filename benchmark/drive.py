"""Runs the unmodified app modules and starts one typing run. Keys are only sent while the test window has focus."""
import ctypes, json, pathlib, sys, time
import os
S = os.environ['NT_BENCH']  # folder holding nt\ (source), venv\ and rel\ (original exe)
sys.path.insert(0, S + r"\nt")
d = pathlib.Path(sys.argv[1]); cfg = json.loads(sys.argv[2])
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from core import key_dispatcher as kd
from core.hotkeys import HotkeyListener
from core.paths import plugin_state_file, plugins_dir, settings_file
from core.plugin_manager import PluginManager
from core.settings import SettingsStore
from ui.notch_window import NotchWindow
from ui.theme import APP_QSS, app_icon

u = ctypes.WinDLL("user32"); u.GetForegroundWindow.restype = ctypes.c_void_p
target = [0]


class Guarded(kd.WindowsDispatcher):
    def _send(self, inputs):
        if u.GetForegroundWindow() != target[0]:
            raise kd.DispatchError("test window lost focus")
        super()._send(inputs)


kd.create_dispatcher = Guarded
app = QApplication([]); app.setWindowIcon(app_icon()); app.setStyleSheet(APP_QSS)
store = SettingsStore(settings_file()); s = store.load()
s.wpm, s.error_rate, s.realism, s.code, s.start_delay = cfg["wpm"], cfg["err"], cfg["realism"], cfg["code"], 0.0
pm = PluginManager(plugins_dir(), plugin_state_file()); pm.load_all()
pm.set_toggle_state("realism", s.realism); pm.set_toggle_state("code", s.code)
hk = HotkeyListener()
w = NotchWindow(s, store, pm, hk)
if cfg["hook"]:
    hk.start()
w.show(); w.restore_from_tab(animated=False); w._input.setPlainText(cfg["text"])


def wait_go():
    if not (d / "hwnd").exists():
        return
    t.stop(); target[0] = int((d / "hwnd").read_text())
    QTimer.singleShot(1500, begin)


def begin():
    print("START", flush=True); w.start_typing()
    w._worker.runFinished.connect(lambda ok, a, b: print("END", json.dumps({"ok": ok, "typed": a, "total": b, "warning": w._warning.message}), flush=True))


t = QTimer(); t.timeout.connect(wait_go); t.start(100)
QTimer.singleShot(55000, app.quit)
import os
print("PID", os.getpid(), flush=True)
app.exec()
