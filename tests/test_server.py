"""The local web server that both `keptwise serve` and the desktop app use."""

import socket
import urllib.request

import pytest

from keptwise import server
from keptwise.web import create_app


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
