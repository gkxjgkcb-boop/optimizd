"""Prevent two copies of the app from running at once (local socket lock)."""
from __future__ import annotations

import socket


class SingleInstance:
    def __init__(self, port: int):
        self.port = port
        self._sock: socket.socket | None = None

    def acquire(self) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", self.port))
        except OSError:
            sock.close()
            return False
        self._sock = sock
        return True

    def release(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
