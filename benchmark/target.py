"""A plain text window that receives the test keystrokes. argv[1] = folder for handshake files."""
import ctypes, pathlib, sys
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QPlainTextEdit
d = pathlib.Path(sys.argv[1])
app = QApplication([])
e = QPlainTextEdit(); e.setWindowTitle("NotchType test window - please don't touch"); e.resize(700, 400)
e.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True); e.show()
h = int(e.winId()); u = ctypes.windll.user32


def grab():
    u.keybd_event(0x12, 0, 0, 0); u.SetForegroundWindow(ctypes.c_void_p(h)); u.keybd_event(0x12, 0, 2, 0)
    e.activateWindow(); e.setFocus()


def poll():
    if (d / "stop").exists():
        (d / "text").write_text(e.toPlainText(), encoding="utf-8"); app.quit()


QTimer.singleShot(400, grab)
QTimer.singleShot(1200, lambda: (e.clear(), e.setFocus(), (d / "hwnd").write_text(str(h))))
t = QTimer(); t.timeout.connect(poll); t.start(200)
QTimer.singleShot(60000, app.quit)
app.exec()
