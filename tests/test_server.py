"""The local web server that both `keptwise serve` and the desktop app use."""

import hashlib
import socket
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from keptwise import server
from keptwise.web import PROOF_HEADER, create_app


@pytest.fixture
def running(tmp_path):
    db = tmp_path / "keptwise.db"
    local = server.LocalServer(create_app(db), port=server.choose_port(0))
    local.start()
    yield db, local
    local.stop()
    local.wait()


def test_serves_until_stopped(running):
    _, local = running
    assert server.is_running(local.url)
    assert local.running
    local.stop()
    local.wait()
    assert not local.running
    assert not server.is_running(local.url)


def test_can_be_stopped_by_keptwise_stop(running):
    _, local = running
    request = urllib.request.Request(local.url + "shutdown", method="POST")
    urllib.request.urlopen(request, timeout=5).close()
    local.wait()
    assert not local.running


def test_says_which_database_it_serves(running, tmp_path):
    db, local = running
    assert server.is_serving(local.url, db)
    assert not server.is_serving(local.url, tmp_path / "someone-else.db")


def test_a_stranger_cannot_pretend_to_have_your_database(running, tmp_path):
    """Knowing where your database is isn't enough: only its own Keptwise can answer."""
    db, _ = running

    class Pretender(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header(PROOF_HEADER, hashlib.sha256(str(db).encode()).hexdigest())
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Pretender) as fake:
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{fake.server_port}/"
        assert server.is_running(url)
        assert not server.is_serving(url, db)
        fake.shutdown()


def test_a_port_in_use_is_an_ordinary_error(running, tmp_path):
    _, local = running
    port = int(local.url.rstrip("/").rsplit(":", 1)[1])
    with pytest.raises(OSError, match=str(port)):
        server.LocalServer(create_app(tmp_path / "other.db"), port=port)


def test_never_looks_up_this_computers_name(tmp_path, monkeypatch):
    """macOS asks to "find devices on local networks" if we do."""

    def lookup(*_):
        raise AssertionError("looked up a name on the network")

    monkeypatch.setattr(socket, "getfqdn", lookup)
    monkeypatch.setattr(socket, "gethostbyaddr", lookup)
    local = server.LocalServer(create_app(tmp_path / "keptwise.db"), port=server.choose_port(0))
    local.start()
    assert server.is_running(local.url)
    local.stop()
    local.wait()


def test_a_web_proxy_is_not_used_for_this_computer(running, monkeypatch):
    _, local = running
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.delenv("no_proxy", raising=False)
    assert server.is_running(local.url)


def test_nothing_running_serves_nothing(tmp_path):
    url = f"http://127.0.0.1:{server.choose_port(0)}/"
    assert not server.is_serving(url, tmp_path / "keptwise.db")


def test_choose_port_keeps_the_usual_one_when_free():
    free = server.choose_port(0)
    assert server.choose_port(free) == free


def test_choose_port_avoids_one_in_use():
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        assert server.choose_port(taken) not in (0, taken)


def test_stops_by_itself_when_unused(tmp_path):
    local = server.LocalServer(
        create_app(tmp_path / "keptwise.db"),
        port=server.choose_port(0),
        idle_timeout=0.2,
        check_every=0.05,
    )
    local.start()
    local.wait()
    assert not local.running


def test_serve_opens_no_browser_when_the_port_is_taken(tmp_path, monkeypatch):
    """It would show the other program's page."""
    from click.testing import CliRunner

    from keptwise import cli

    timers = []
    monkeypatch.setattr(cli.threading, "Timer", lambda *args: timers.append(args))
    with socket.create_server(("127.0.0.1", 0)) as other_program:
        port = str(other_program.getsockname()[1])
        result = CliRunner().invoke(
            cli.app, ["--db", str(tmp_path / "k.db"), "serve", "--port", port]
        )
    assert "already in use" in result.output
    assert timers == []
