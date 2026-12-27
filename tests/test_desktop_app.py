"""The desktop app, with a stand-in for the window toolkit (nothing is drawn)."""

import sqlite3
import sys
import threading
import time
import urllib.request
from types import SimpleNamespace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from webview.errors import WebViewException

from keptwise import auth, server
from keptwise import db as storage
from keptwise_desktop import app as desktop
from keptwise_desktop.session import Session


class FakeWindow:
    def __init__(self, title, **options):
        self.title, self.options = title, options
        self.said, self.loaded, self.shown = [], [], 0
        self.confirms, self.restored = True, 0
        self.native = None  # until it's drawn, as in pywebview
        self.state = "Normal"

    def restore(self):
        self.restored += 1

    def show(self):
        self.shown += 1
        self.native = SimpleNamespace(WindowState=self.state)

    def run_js(self, script):
        self.said.append(script)

    def load_url(self, url):
        self.loaded.append(url)

    def create_confirmation_dialog(self, _title, _message):
        return self.confirms


@pytest.fixture
def toolkit(monkeypatch):
    """Records windows. ``while_open`` runs where the real one would wait for you."""
    fake = SimpleNamespace(
        windows=[], browser=[], modes=[], while_open=lambda: None, renderer="fake"
    )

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
    monkeypatch.setattr(desktop, "screen_size", lambda: (1366, 768))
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


def test_fits_on_a_small_laptop(app, toolkit):
    toolkit.while_open = app.open_demo
    app.run()
    for window in toolkit.windows:
        assert (window.options["width"], window.options["height"]) == (1180, 768 - desktop.BARS)


@given(width=st.integers(640, 8000), height=st.integers(480, 5000))
def test_the_window_never_opens_bigger_than_the_screen(width, height):
    wide, high = desktop.fit(width, height)
    assert 380 <= wide <= min(width, 1180)
    assert 390 <= high <= min(height - desktop.BARS, 820)


@given(width=st.integers(640, 8000), height=st.integers(480, 5000))
def test_the_whole_window_is_on_the_screen_on_windows(width, height):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(desktop, "sys", SimpleNamespace(platform="win32"))
        patch.setattr(desktop, "screen_size", lambda: (width, height))
        wide, high = desktop.fit(width, height)
        x, y = desktop.position((wide, high))
    assert x >= 0
    assert x + wide <= width
    assert y >= 0
    assert y + high <= height - desktop.BARS


@pytest.mark.skipif(sys.platform != "win32", reason="asks Windows itself")
def test_windows_says_how_big_the_screen_is():
    width, height = desktop.screen_size()
    assert width >= 640
    assert height >= 480


def test_starting_it_again_shows_the_first_window(app, toolkit):
    def start_again():
        second = desktop.DesktopApp(Session(app.session.db_path, port=app.session._port))
        second.run()
        wait_until(lambda: toolkit.windows[0].shown)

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


def post(url):
    urllib.request.urlopen(urllib.request.Request(url, method="POST"), timeout=5).close()


def wait_until(true):
    deadline = time.monotonic() + 5
    while not true():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def test_a_closing_app_is_not_asked_for_its_window(app, toolkit):
    def close_everything():
        toolkit.windows.clear()
        url = f"http://127.0.0.1:{app.session._port}/"
        assert server.ask_to_show(url) is None

    toolkit.while_open = close_everything
    app.run()


def test_uses_its_usual_size_if_there_is_no_screen(monkeypatch):
    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(desktop, "webview", SimpleNamespace(screens=[]))
    assert desktop.fit(*desktop.screen_size()) == desktop.SIZE


def test_allows_for_the_smallest_screen(monkeypatch):
    screens = [SimpleNamespace(width=3840, height=2160), SimpleNamespace(width=1366, height=768)]
    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(desktop, "webview", SimpleNamespace(screens=screens))
    assert desktop.screen_size() == (1366, 768)


def close(toolkit, window):
    """What pywebview does when you close one of several windows."""
    toolkit.windows.remove(window)


@pytest.mark.parametrize("still_listed", [True, False])
def test_the_password_stays_if_the_window_cannot_ask(app, toolkit, still_listed):
    """pywebview answers -1 on Linux when the window has just gone."""
    conn = storage.connect(app.session.db_path)
    auth.set_password(conn, "correct horse")

    def reset():
        toolkit.windows[0].confirms = -1
        if not still_listed:
            close(toolkit, toolkit.windows[0])
        app.reset_password()

    toolkit.while_open = reset
    app.run()
    assert auth.has_password(conn)
    conn.close()


def test_starting_again_reopens_a_closed_window(app, toolkit):
    """The made-up data's window can still be open, so the app is still running."""

    def close_then_start_again():
        app.open_demo()
        close(toolkit, toolkit.windows[0])
        desktop.DesktopApp(Session(app.session.db_path, port=app.session._port)).run()
        wait_until(lambda: len(toolkit.windows) == 2)

    toolkit.while_open = close_then_start_again
    app.run()
    assert [w.title for w in toolkit.windows] == ["Keptwise – made-up data", "Keptwise"]


def test_a_damaged_database_is_explained_in_the_window(app, toolkit):
    app.session.db_path.write_bytes(b"not a database" * 100)
    app.run()
    assert "couldn’t open" in toolkit.windows[0].options["html"]


def test_a_damaged_database_is_explained_in_the_browser(app, toolkit):
    toolkit.renderer = "mshtml"
    app.session.db_path.write_bytes(b"not a database" * 100)
    app.run()
    with urllib.request.urlopen(toolkit.browser[0]) as page:
        assert "couldn’t open" in page.read().decode()


@pytest.mark.skipif(sys.platform == "win32", reason="already private on Windows")
def test_only_you_can_read_what_the_window_remembers(app, toolkit, tmp_path):
    toolkit.while_open = lambda: toolkit.modes.append((tmp_path / "window").stat().st_mode & 0o777)
    app.run()
    assert toolkit.modes == [0o700]


@pytest.mark.parametrize(
    ("platform", "state", "restored"),
    [("win32", "Maximized", 0), ("win32", "Minimized", 1), ("linux", None, 1)],
)
def test_coming_forward_keeps_a_window_maximised(monkeypatch, platform, state, restored):
    window = FakeWindow("Keptwise")
    window.state = state
    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform=platform))
    desktop.bring_forward(window)
    assert (window.restored, window.shown) == (restored, 1)


@pytest.mark.parametrize(
    ("platform", "starts"), [("win32", b"\0\0\1\0"), ("darwin", b"\x89PNG"), ("linux", b"\x89PNG")]
)
def test_the_icon_is_a_kind_the_computer_can_read(monkeypatch, platform, starts):
    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform=platform))
    assert desktop.icon().read_bytes().startswith(starts)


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


def test_the_browser_version_does_what_its_pages_offer(app, toolkit, monkeypatch):
    toolkit.renderer = "mshtml"
    auth_db = storage.connect(app.session.db_path)
    auth.set_password(auth_db, "correct horse")
    auth_db.close()

    def browse(url):
        toolkit.browser.append(url)
        if len(toolkit.browser) > 1:
            return
        with urllib.request.urlopen(url, timeout=5) as page:
            assert "uvx keptwise password --remove" in page.read().decode()
        desktop.DesktopApp(Session(app.session.db_path, port=app.session._port)).run()
        app.session.desktop.open_demo()  # what the pages' button calls
        post(url + "shutdown")
        assert server.is_running(toolkit.browser[2])  # still there to look around
        post(toolkit.browser[2] + "shutdown")

    monkeypatch.setattr(desktop.webbrowser, "open", browse)
    app.run()
    main, again, demo = toolkit.browser
    assert again == main
    assert demo != main
    assert toolkit.windows == []


def test_the_computers_language_does_not_change_dates(toolkit, monkeypatch):
    """Drawing toolkits switch to it, which would break reading months like "Jan"."""
    import locale

    changes = []
    monkeypatch.setattr(desktop.locale, "setlocale", lambda *args: changes.append(args))
    assert desktop.can_draw()
    assert changes == [(locale.LC_TIME, "C")]
