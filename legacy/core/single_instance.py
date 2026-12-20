"""Single-instance guard built on QLocalServer / QLocalSocket.

The first launch owns a per-user local server; any later launch forwards an
ACTIVATE message so the existing notch window shows itself and raises.
"""

from __future__ import annotations

import getpass
import hashlib
import os
import re

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from .config import APP_NAME, ORG_NAME


def make_server_name(user: str | None = None) -> str:
    user = user or getpass.getuser() or os.environ.get("USERNAME") or "user"
    digest = hashlib.sha1(f"{ORG_NAME}/{APP_NAME}/{user}".encode("utf-8")).hexdigest()[:10]
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", user)[:24] or "user"
    return f"{APP_NAME}-{safe}-{digest}"


class SingleInstance(QObject):
    activationRequested = Signal()

    MESSAGE = b"ACTIVATE\n"

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.name = name or make_server_name()
        self._server: QLocalServer | None = None
        self._primary = False

    @property
    def is_primary(self) -> bool:
        return self._primary

    # -- second-instance side -------------------------------------------------

    def notify_existing(self, timeout_ms: int = 400) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(self.name)
        if not sock.waitForConnected(timeout_ms):
            return False
        sock.write(self.MESSAGE)
        sock.flush()
        sock.waitForBytesWritten(timeout_ms)
        sock.disconnectFromServer()
        return True

    # -- first-instance side --------------------------------------------------

    def acquire(self) -> bool:
        """Try to become the primary instance. Returns False for a 2nd launch."""
        if self.notify_existing(250):
            self._primary = False
            return False

        # No listener answered: remove a stale socket/pipe left by a crash.
        QLocalServer.removeServer(self.name)
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.newConnection.connect(self._on_new_connection)
        if not server.listen(self.name):
            # A concurrent launch may have won the race after our probe.
            if self.notify_existing(250):
                self._primary = False
                return False
            # Never refuse to start because of an exotic IPC failure.
            self._server = None
            self._primary = True
            return True
        self._server = server
        self._primary = True
        return True

    def _on_new_connection(self) -> None:
        server = self._server
        if server is None:
            return
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()
            if sock is None:
                break
            sock.setProperty("autotyperHandled", False)
            sock.readyRead.connect(lambda s=sock: self._handle_socket(s))
            sock.disconnected.connect(sock.deleteLater)
            self._handle_socket(sock)

    def _handle_socket(self, sock: QLocalSocket) -> None:
        try:
            data = bytes(sock.readAll())
        except RuntimeError:
            return
        if not data or sock.property("autotyperHandled"):
            return
        if b"ACTIVATE" in data:
            sock.setProperty("autotyperHandled", True)
            self.activationRequested.emit()

    def close(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.close()
        self._primary = False
