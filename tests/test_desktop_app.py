"""The desktop app, with a stand-in for the window toolkit (nothing is drawn)."""

import sqlite3
import threading
import urllib.request
from types import SimpleNamespace

import pytest
from webview.errors import WebViewException

from keptwise import auth, server
from keptwise import db as storage
from keptwise_desktop import app as desktop
from keptwise_desktop.session import Session


class FakeWindow:
    def __init__(self, title, **options):
        self.title, self.options = title, options
        self.said, self.loaded, self.shown = [], [], 0
        self.confirms = True

    def restore(self):
        pass

    def show(self):
        self.shown += 1

    def run_js(self, script):
        self.said.append(script)

    def load_url(self, url):
        self.loaded.append(url)

    def create_confirmation_dialog(self, _title, _message):
        return self.confirms


@pytest.fixture
def toolkit(monkeypatch):
    """Records windows. ``while_open`` runs where the real one would wait for you."""
    fake = SimpleNamespace(windows=[], browser=[], while_open=lambda: None, renderer="fake")

    def create_window(title, **options):
        window = FakeWindow(title, **options)
        fake.windows.append(window)
        return window

    def start(**options):
        fake.options = options
        fake.while_open()

    monkeypatch.setattr(desktop.webview, "create_window", create_window)
    monkeypatch.setattr(desktop.webview, "windows", fake.windows)
    monkeypatch.setattr(desktop.webview, "start", start)
    monkeypatch.setattr(desktop, "initialize", lambda: SimpleNamespace(renderer=fake.renderer))
    monkeypatch.setattr(desktop.webbrowser, "open", fake.browser.append)
    return fake


@pytest.fixture
def app(tmp_path, toolkit):
    session = Session(
        tmp_path / "keptwise.db", port=server.choose_port(0), demo_port=server.choose_port(0)
    )
    yield desktop.DesktopApp(session)
    session.close()


def test_shows_keptwise_in_its_own_window_and_stops_when_closed(app, toolkit, tmp_path):
    def look():
        url = toolkit.windows[0].options["url"]
        assert server.is_serving(url, tmp_path / "keptwise.db")

    toolkit.while_open = look
    app.run()
    assert not server.is_running(toolkit.windows[0].options["url"])
    assert toolkit.browser == []


def test_starting_it_again_shows_the_first_window(app, toolkit):
    def start_again():
        second = desktop.DesktopApp(Session(app.session.db_path, port=app.session._port))
        second.run()

    toolkit.while_open = start_again
    app.run()
    assert len(toolkit.windows) == 1
    assert toolkit.windows[0].shown == 1


def test_shows_a_keptwise_started_from_a_terminal(app, toolkit):
    from keptwise.web import create_app

    other = server.LocalServer(create_app(app.session.db_path), port=app.session._port)
    other.start()
    app.run()
    assert toolkit.windows[0].options["url"] == other.url
    assert other.running  # not ours to stop
    other.stop()
    other.wait()


def test_the_demo_opens_once_from_the_pages(app, toolkit, tmp_path):
    def press_twice():
        url = toolkit.windows[0].options["url"]
        with urllib.request.urlopen(url + "setup", timeout=5) as page:
            assert "Try it with made-up data" in page.read().decode()
        for _ in range(2):
            request = urllib.request.Request(url + "desktop/demo", method="POST")
            urllib.request.urlopen(request, timeout=5).close()
        assert server.is_serving(toolkit.windows[1].options["url"], tmp_path / "demo.db")

    toolkit.while_open = press_twice
    app.run()
    assert [w.title for w in toolkit.windows] == ["Keptwise", "Keptwise – made-up data"]
    assert toolkit.windows[1].shown == 1


@pytest.mark.parametrize("sure", [True, False])
def test_reset_password(app, toolkit, sure):
    conn = storage.connect(app.session.db_path)
    auth.set_password(conn, "correct horse")

    def reset():
        toolkit.windows[0].confirms = sure
        app.reset_password()

    toolkit.while_open = reset
    app.run()
    assert auth.has_password(conn) is not sure
    assert bool(toolkit.windows[0].loaded) is sure
    conn.close()


def test_the_login_page_only_asks_the_window_to_reset(app, toolkit):
    """Anyone on this computer can reach the address, so it can't reset by itself."""
    conn = storage.connect(app.session.db_path)
    auth.set_password(conn, "correct horse")
    asked = threading.Event()

    def press():
        url = toolkit.windows[0].options["url"]
        with urllib.request.urlopen(url, timeout=5) as page:
            assert "Reset password" in page.read().decode()
        toolkit.windows[0].create_confirmation_dialog = lambda *_: asked.set()  # says no
        request = urllib.request.Request(url + "desktop/reset-password", method="POST")
        urllib.request.urlopen(request, timeout=5).close()
        assert asked.wait(5)

    toolkit.while_open = press
    app.run()
    assert auth.has_password(conn)
    conn.close()


def test_a_failed_reset_is_shown(app, toolkit, monkeypatch):
    def fail():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(app.session, "reset_password", fail)
    toolkit.while_open = app.reset_password
    app.run()
    assert "database is locked" in toolkit.windows[0].said[0]


def test_settings_shows_the_version_and_where_to_update(app, toolkit):
    def look():
        with urllib.request.urlopen(toolkit.windows[0].options["url"] + "settings") as page:
            text = page.read().decode()
        assert f"Version {desktop.app_version()}." in text
        assert "Check for updates" in text

    toolkit.while_open = look
    app.run()


def test_a_problem_is_shown_in_the_window(app, toolkit, monkeypatch):
    def fail(**_):
        raise OSError("<disk full>")

    monkeypatch.setattr(app.session, "open", fail)
    app.run()
    assert "&lt;disk full&gt;" in toolkit.windows[0].options["html"]


@pytest.mark.parametrize("cause", ["old Windows", "nothing to draw with"])
def test_falls_back_to_the_browser(app, toolkit, monkeypatch, cause):
    if cause == "old Windows":
        toolkit.renderer = "mshtml"
    else:

        def missing():
            raise WebViewException("no toolkit")

        monkeypatch.setattr(desktop, "initialize", missing)

    def browse(url):
        assert server.is_running(url)
        toolkit.browser.append(url)
        urllib.request.urlopen(urllib.request.Request(url + "shutdown", method="POST")).close()

    monkeypatch.setattr(desktop.webbrowser, "open", browse)
    app.run()
    assert len(toolkit.browser) == 1
    assert toolkit.windows == []


def test_the_computers_language_does_not_change_dates(toolkit, monkeypatch):
    """Drawing toolkits switch to it, which would break reading months like "Jan"."""
    import locale

    changes = []
    monkeypatch.setattr(desktop.locale, "setlocale", lambda *args: changes.append(args))
    assert desktop.can_draw()
    assert changes == [(locale.LC_TIME, "C")]
