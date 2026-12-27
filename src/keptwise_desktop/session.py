"""What the desktop app runs behind its window. Knows nothing about windows."""

from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import suppress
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

LAST_URL = "desktop_url"  # the setting that says where the app was last running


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
        self._idle_timeout: float = 0
        self._main: LocalServer | None = None
        self._demo: LocalServer | None = None
        self._opening = threading.Lock()  # the menu and the pages both open the demo

    def show_existing(self) -> bool:
        """If the app is already open with this data, bring its window to the front."""
        deadline = time.monotonic() + 5
        while url := self._already_serving():
            shown = ask_to_show(url)
            if shown is not None or time.monotonic() > deadline:
                return bool(shown)
            time.sleep(0.1)  # it's closing, so start afresh once it has gone
        return False

    def open(self, *, idle_timeout: float = 0) -> str:
        """Your own data."""
        with self._opening:
            if self._main and self._main.running:
                return self._main.url
            if url := self._already_serving():  # by `keptwise serve`
                return url
            self._idle_timeout = idle_timeout
            self._main = self._start(self.db_path, self._port, self.desktop, idle_timeout)
            with suppress(OSError, sqlite3.Error):  # it works without
                self._remember(self._main.url)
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
            self._demo = self._start(path, self._demo_port, Desktop(), self._idle_timeout)
            return self._demo.url

    def reset_password(self) -> None:
        conn = storage.connect(self.db_path)
        try:
            auth.remove_password(conn)
        finally:
            conn.close()

    def wait(self) -> None:
        """Until what this app started has stopped."""
        if self._main:
            self._main.wait(None)
        if self._demo:
            self._demo.wait(None)

    def close(self) -> None:
        """Stop what this app started, and nothing else."""
        started = [server for server in (self._main, self._demo) if server]
        for server in started:
            server.stop()
        for server in started:
            server.wait()

    def _already_serving(self) -> str | None:
        """Where Keptwise is running with this data: the usual port, or the last one used."""
        usual = _address(self._port)
        for url in dict.fromkeys((usual, self._last_used())):
            if url and is_serving(url, self.db_path):
                return url
        return None

    def _last_used(self) -> str | None:
        if not self.db_path.exists():
            return None
        conn = storage.connect(self.db_path)
        try:
            return storage.get_setting(conn, LAST_URL)
        finally:
            conn.close()

    def _remember(self, url: str) -> None:
        """So starting it again finds it, even when the usual port was taken."""
        conn = storage.connect(self.db_path)
        try:
            with conn:
                storage.set_setting(conn, LAST_URL, url)
        finally:
            conn.close()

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
