"""The web server that runs on this computer, for ``keptwise serve`` and the desktop app."""

from __future__ import annotations

import hmac
import http.client
import logging
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

from flask import Flask
from werkzeug.serving import make_server

from . import db as storage
from .web import PROOF_HEADER, proof

LOCAL_HOST = "127.0.0.1"
DEFAULT_PORT = 8765  # 5000 clashes with AirPlay Receiver on macOS
DEMO_PORT = DEFAULT_PORT + 1


class LocalServer:
    """Serves the app until :meth:`stop`, or until it's been unused for ``idle_timeout``."""

    def __init__(
        self,
        flask_app: Flask,
        *,
        host: str = LOCAL_HOST,
        port: int = DEFAULT_PORT,
        idle_timeout: float = 0,
        check_every: float = 15,
    ) -> None:
        """Listen on ``port``. ``idle_timeout`` is in seconds (0 = keep running)."""
        logging.getLogger("werkzeug").setLevel(logging.WARNING)  # no per-request log lines
        self.url = f"http://{url_host(host)}:{port}/"
        self._idle_timeout = idle_timeout
        self._check_every = check_every
        self._last_used = time.monotonic()
        self._finished = threading.Event()
        flask_app.before_request(self._touch)
        flask_app.config["SHUTDOWN"] = self.stop
        # Windows would let two programs share the port, so check first.
        if sys.platform == "win32" and _free_port(host, port) is None:
            raise OSError(f"Port {port} is already in use, or can't be used.")
        try:
            self._server = make_server(host, port, flask_app, threaded=True)
        except SystemExit as exc:  # how Werkzeug reports a port it can't use
            raise OSError(f"Port {port} is already in use, or can't be used.") from exc

    @property
    def running(self) -> bool:
        return not self._finished.is_set()

    def run(self) -> None:
        """Serve, and return once stopped."""
        if self._idle_timeout > 0:
            threading.Thread(target=self._watch, daemon=True).start()
        try:
            self._server.serve_forever()
        finally:
            self._server.server_close()
            self._finished.set()

    def start(self) -> None:
        """Serve in the background."""
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self) -> None:
        """Ask it to stop, without waiting: a request being answered may be what's asking."""
        threading.Thread(target=self._server.shutdown, daemon=True).start()

    def wait(self, timeout: float = 5) -> None:
        """Wait until it has stopped."""
        self._finished.wait(timeout)

    def _touch(self) -> None:
        self._last_used = time.monotonic()

    def _watch(self) -> None:
        while not self._finished.wait(self._check_every):
            if time.monotonic() - self._last_used > self._idle_timeout:
                self._server.shutdown()


def url_host(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def is_running(url: str) -> bool:
    """Whether Keptwise answers at ``url``."""
    return _ask(url, "") is not None


def is_serving(url: str, db_path: Path | str) -> bool:
    """Whether Keptwise answers at ``url`` with this very database.

    Another account on this computer may be using the usual port, so it has to prove it
    can read the database.
    """
    if not Path(db_path).exists():
        return False
    conn = storage.connect(db_path)
    try:
        secret = storage.get_setting(conn, "secret_key")
    finally:
        conn.close()
    if not secret:
        return False  # never been served
    challenge = secrets.token_hex(16)
    answer = _ask(url, challenge)
    return answer is not None and hmac.compare_digest(answer, proof(secret, challenge))


def _ask(url: str, challenge: str) -> str | None:
    """The proof given by the Keptwise at ``url`` ("" from older versions), or None."""
    try:
        with urllib.request.urlopen(f"{url}healthz?challenge={challenge}", timeout=1) as response:
            return response.headers.get(PROOF_HEADER, "") if response.read() == b"ok" else None
    except (OSError, http.client.HTTPException):  # nothing there, or not a web server
        return None


def choose_port(preferred: int) -> int:
    """``preferred`` if nothing is using it, otherwise any free port."""
    port = _free_port(LOCAL_HOST, preferred) or _free_port(LOCAL_HOST, 0)
    if port is None:
        raise OSError("No free port on this computer.")
    return port


def _free_port(host: str, port: int) -> int | None:
    """``port`` (or any, for 0) if it can be listened on, otherwise None."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        if sys.platform != "win32":  # on Windows this would share a port in use
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return None
        return probe.getsockname()[1]
