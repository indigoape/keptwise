"""What the desktop app does behind its buttons. Knows nothing about windows."""

from __future__ import annotations

from pathlib import Path

from keptwise import auth, demo
from keptwise import db as storage
from keptwise.seed import seed
from keptwise.server import (
    DEFAULT_PORT,
    DEMO_PORT,
    LOCAL_HOST,
    LocalServer,
    choose_port,
    is_serving,
)
from keptwise.web import create_app


class Session:
    """The Keptwise (and demo) this window started. Each method returns an address to open."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        port: int = DEFAULT_PORT,
        demo_port: int = DEMO_PORT,
    ) -> None:
        self.db_path = db_path or storage.default_db_path()
        self._port = port
        self._demo_port = demo_port
        self._main: LocalServer | None = None
        self._demo: LocalServer | None = None

    def open(self) -> str:
        """Your own data."""
        if self._main and self._main.running:
            return self._main.url
        url = _address(self._port)
        if is_serving(url, self.db_path):  # started by another window or `keptwise serve`
            return url
        self._main = _start(self.db_path, self._port)
        return self._main.url

    def open_demo(self) -> str:
        """A made-up year, in its own database."""
        if self._demo and self._demo.running:
            return self._demo.url
        url = _address(self._demo_port)
        if is_serving(url, self.db_path.with_name("demo.db")):
            return url
        path = demo.fresh_path(self.db_path)
        conn = storage.connect(path)
        try:
            seed(conn)
            demo.build(conn)
        finally:
            conn.close()
        self._demo = _start(path, self._demo_port)
        return self._demo.url

    def reset_password(self) -> bool:
        """Remove the password. False if there wasn't one."""
        conn = storage.connect(self.db_path)
        try:
            if not auth.has_password(conn):
                return False
            auth.remove_password(conn)
            return True
        finally:
            conn.close()

    def close(self) -> None:
        """Stop what this window started, and nothing else."""
        started = [server for server in (self._main, self._demo) if server]
        for server in started:
            server.stop()
        for server in started:
            server.wait()


def _address(port: int) -> str:
    return f"http://{LOCAL_HOST}:{port}/"


def _start(db_path: Path, port: int) -> LocalServer:
    server = LocalServer(create_app(db_path, desktop=True), port=choose_port(port))
    server.start()
    return server
