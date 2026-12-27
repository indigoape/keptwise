"""What the desktop app runs behind its window. Knows nothing about windows."""

from __future__ import annotations

import threading
from pathlib import Path

from keptwise import auth, demo
from keptwise import db as storage
from keptwise.seed import seed
from keptwise.server import (
    DEFAULT_PORT,
    DEMO_PORT,
    LOCAL_HOST,
    LocalServer,
    ask_to_show,
    choose_port,
    is_serving,
)
from keptwise.web import Desktop, create_app


class Session:
    """The Keptwise (and demo) this app started. ``open`` methods return an address."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        port: int = DEFAULT_PORT,
        demo_port: int = DEMO_PORT,
    ) -> None:
        self.db_path = db_path or storage.default_db_path()
        self.desktop = Desktop()  # what the pages can ask the window to do
        self._port = port
        self._demo_port = demo_port
        self._main: LocalServer | None = None
        self._demo: LocalServer | None = None
        self._opening = threading.Lock()  # the menu and the pages both open the demo

    def show_existing(self) -> bool:
        """If the app is already open with this data, bring its window to the front."""
        url = _address(self._port)
        return is_serving(url, self.db_path) and ask_to_show(url)

    def open(self, *, idle_timeout: float = 0) -> str:
        """Your own data."""
        with self._opening:
            if self._main and self._main.running:
                return self._main.url
            url = _address(self._port)
            if is_serving(url, self.db_path):  # by `keptwise serve`
                return url
            self._main = self._start(self.db_path, self._port, self.desktop, idle_timeout)
            return self._main.url

    def open_demo(self) -> str:
        """A made-up year, in its own database."""
        with self._opening:
            if self._demo and self._demo.running:
                return self._demo.url
            url = _address(self._demo_port)
            if is_serving(url, demo.demo_path(self.db_path)):
                return url
            path = demo.fresh_path(self.db_path)
            conn = storage.connect(path)
            try:
                seed(conn)
                demo.build(conn)
            finally:
                conn.close()
            self._demo = self._start(path, self._demo_port, Desktop())
            return self._demo.url

    def has_password(self) -> bool:
        conn = storage.connect(self.db_path)
        try:
            return auth.has_password(conn)
        finally:
            conn.close()

    def reset_password(self) -> None:
        conn = storage.connect(self.db_path)
        try:
            auth.remove_password(conn)
        finally:
            conn.close()

    def wait(self) -> None:
        """Until your own data's server stops, if this app started it."""
        if self._main:
            self._main.wait(None)

    def close(self) -> None:
        """Stop what this app started, and nothing else."""
        started = [server for server in (self._main, self._demo) if server]
        for server in started:
            server.stop()
        for server in started:
            server.wait()

    @staticmethod
    def _start(db_path: Path, port: int, desktop: Desktop, idle_timeout: float = 0) -> LocalServer:
        server = LocalServer(
            create_app(db_path, desktop=desktop),
            port=choose_port(port),
            idle_timeout=idle_timeout,
        )
        server.start()
        return server


def _address(port: int) -> str:
    return f"http://{LOCAL_HOST}:{port}/"
