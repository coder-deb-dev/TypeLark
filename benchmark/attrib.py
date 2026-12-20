"""Where do memory and startup time go? Same steps as main.py, one at a time. Also headless bug checks."""
import os, sys, time
import psutil
import os
S = os.environ['NT_BENCH']  # folder holding nt\ (source), venv\ and rel\ (original exe)
os.environ["APPDATA"] = S + r"\appdata2"
sys.path.insert(0, S + r"\nt")
P = psutil.Process()
last = [time.perf_counter(), P.memory_full_info()]


def step(label):
    t, m = time.perf_counter(), P.memory_full_info()
    print(f"{label:38s} +{(t-last[0])*1000:7.0f} ms  USS {m.uss/2**20:6.1f} MB ({(m.uss-last[1].uss)/2**20:+5.1f})  WS {m.rss/2**20:6.1f}")
    last[:] = [time.perf_counter(), P.memory_full_info()]


step("bare Python + psutil")
from PySide6 import QtCore, QtGui, QtWidgets
step("import QtCore/QtGui/QtWidgets")
from PySide6 import QtNetwork
step("import QtNetwork (single-instance only)")
app = QtWidgets.QApplication([])
step("QApplication")
from ui.theme import APP_QSS, app_icon
ic = app_icon(); app.setWindowIcon(ic); app.setStyleSheet(APP_QSS)
step("app_icon (decode 1.1 MB PNG) + QSS")
from core.settings import SettingsStore
from core.paths import settings_file, plugin_state_file, plugins_dir
from core.plugin_manager import PluginManager
pm = PluginManager(plugins_dir(), plugin_state_file()); pm.load_all()
step("plugins: import 3 files")
from core.hotkeys import HotkeyListener
from ui.notch_window import NotchWindow
store = SettingsStore(settings_file())
w = NotchWindow(store.load(), store, pm, None)
step("build NotchWindow + both drawers")
w.show(); app.processEvents()
step("first show")
hk = HotkeyListener(); hk.start(); time.sleep(0.3)
step("pynput import + hook (incl 300ms wait)")

print("\n-- checks")
src = QtGui.QPixmap(S + r"\nt\NotchType.png"); print("icon source px:", src.width(), "x", src.height())
w.restore_from_tab(animated=False); app.processEvents()
one = w._input.height()
for n in (1, 4, 10, 40):
    w._input.setPlainText("\n".join(f"line {i}" for i in range(n))); app.processEvents()
    print(f"input height with {n:2d} lines: {w._input.height()} px (single line = {one}, max = {w._input._max_height()})")

import random
from core.typing_engine import TypingWorker, estimate_base_delay
from core.plugin_manager import PluginPipeline
text = ("The quick brown fox jumps over the lazy dog. " * 200)
pipe = PluginPipeline(pm.snapshot()); tw = TypingWorker(text); tw._rng = random.Random(1)
ctx = {"seed": 1, "code_mode": True}
t = time.perf_counter()
for i, c in enumerate(text): tw._compute_delay(c, i, text, pipe, ctx, 0.05)
print(f"per-keystroke delay maths incl. plugins: {(time.perf_counter()-t)/len(text)*1e6:.1f} us")

n = [0]; orig = store._qs.sync
store2 = SettingsStore(settings_file()); real = store2.save
def counted(s): n[0] += 1; real(s)
w._store.save = counted
t = time.perf_counter()
for v in range(20, 301, 5): w._settings_drawer._speed_slider.setValue(v)
print(f"one slider sweep: {n[0]} settings-file writes, {(time.perf_counter()-t)*1000:.0f} ms on UI thread")

import pathlib, tempfile
d = pathlib.Path(tempfile.mkdtemp(dir=S)); (d / "x.py").write_text("import pathlib\npathlib.Path(__file__).with_name('RAN').touch()\nDEFAULT_ENABLED=False\n")
pm2 = PluginManager(d, d / "state.json"); pm2.load_all()
print("disabled plugin: enabled =", pm2.get("x.py").enabled, "| its code ran anyway =", (d / "RAN").exists())
hk.stop()
