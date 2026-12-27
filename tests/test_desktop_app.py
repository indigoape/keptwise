"""The desktop window, on Toga's dummy backend (nothing is drawn)."""

import asyncio
import locale
import sqlite3
import sys

import pytest

if sys.version_info < (3, 11):
    pytest.skip("the desktop app needs Python 3.11", allow_module_level=True)

from keptwise import server
from keptwise_desktop import app as desktop
from keptwise_desktop.session import Session


@pytest.fixture
def opened(monkeypatch):
    urls = []
    monkeypatch.setattr(desktop.webbrowser, "open", urls.append)
    return urls


@pytest.fixture
def app(tmp_path, monkeypatch, opened):
    monkeypatch.setenv("TOGA_BACKEND", "toga_dummy")
    session = Session(
        tmp_path / "keptwise.db", port=server.choose_port(0), demo_port=server.choose_port(0)
    )
    asyncio.set_event_loop(asyncio.new_event_loop())
    made = desktop.build(session)
    yield made
    session.close()


def test_opens_the_browser_on_starting(app, opened, tmp_path):
    app.on_running(app)  # as Toga calls it
    assert len(opened) == 1
    assert server.is_serving(opened[0], tmp_path / "keptwise.db")


def test_buttons(app, opened, tmp_path):
    app.open_button.on_press()
    app.demo_button.on_press()
    assert server.is_serving(opened[0], tmp_path / "keptwise.db")
    assert server.is_serving(opened[1], tmp_path / "demo.db")


def test_closing_stops_the_server(app, opened):
    app.on_running(app)  # as Toga calls it
    app.request_exit()
    assert not server.is_running(opened[0])


def test_a_problem_is_shown_not_hidden(app, monkeypatch, opened):
    shown = []
    monkeypatch.setattr(app, "show_problem", shown.append)

    def fail():
        raise OSError("disk full")

    monkeypatch.setattr(app.session, "open", fail)
    app.open_button.on_press()
    assert "disk full" in str(shown[0])
    assert opened == []


def test_a_failed_password_reset_is_shown(app, monkeypatch):
    shown = []

    async def dialog(box):
        shown.append(type(box).__name__)
        return True

    def fail():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(app, "dialog", dialog)
    monkeypatch.setattr(app.session, "reset_password", fail)
    app.loop.run_until_complete(app._reset_password(None))
    assert shown == ["ConfirmDialog", "ErrorDialog"]


def test_dates_are_read_the_same_as_on_the_command_line(app):
    """Toga switches to the computer's language, which would break months like "Jan"."""
    assert locale.setlocale(locale.LC_TIME) == "C"
