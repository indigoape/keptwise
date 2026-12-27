"""The desktop app's window, which shows Keptwise's own pages."""

from __future__ import annotations

import ctypes
import html
import json
import locale
import sqlite3
import sys
import tempfile
import threading
import webbrowser
from contextlib import suppress
from importlib import metadata
from pathlib import Path

import webview
from webview.errors import WebViewException
from webview.guilib import initialize

from keptwise import db as storage

from .session import Session

RESOURCES = Path(__file__).parent / "resources"

# Drawn by Internet Explorer's old engine, on Windows without WebView2. Too old for our pages.
TOO_OLD = {"mshtml"}

SIZE = (1180, 820)
BARS = 90  # room for the title bar, and a taskbar or dock

# In a browser there's no window to close, so stop after this many seconds unused.
BROWSER_IDLE = 30 * 60


class DesktopApp:
    """One window for your own data, and another for the demo if it's asked for."""

    def __init__(self, session: Session | None = None) -> None:
        self.session = session or Session()
        self.session.desktop.version = app_version()
        self.session.desktop.show = self.show
        self.session.desktop.open_demo = self.open_demo
        self.session.desktop.reset_password = self.reset_password
        self.window: webview.Window | None = None
        self.demo_window: webview.Window | None = None
        self.size = SIZE
        self._opening = threading.Lock()  # starting it again can arrive while we open

    def run(self) -> None:
        """Show Keptwise until its windows are closed."""
        try:
            if self._already_open():
                return
            if not can_draw():
                self._run_in_browser()
                return
            self.size = fit(*screen_size())
            with self._opening:
                self.window = self._open_window()
            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.start(
                # Remembers "Keep me logged in", next to your data.
                private_mode=False,
                storage_path=str(self._window_folder()),
                icon=str(icon()),
            )
        finally:
            self.session.close()

    def show(self) -> bool:
        """Show the window, without waiting for it. False if the app is closing."""
        if self.window is None:
            return True  # about to be drawn
        if not webview.windows:
            return False
        threading.Thread(target=self._show, daemon=True).start()
        return True

    def _show(self) -> None:
        """Bring the window to the front, or open it again if it's been closed."""
        with self._opening:
            if self.window and self.window in webview.windows:
                bring_forward(self.window)
            else:
                self.window = self._open_window()

    def open_demo(self) -> None:
        """The made-up year, in a window of its own."""
        if self.demo_window and self.demo_window in webview.windows:
            bring_forward(self.demo_window)
            return
        try:
            url = self.session.open_demo()
        except (OSError, sqlite3.Error) as problem:
            self._say(f"The made-up data couldn\u2019t be opened: {problem}")
            return
        self.demo_window = create_window("Keptwise \u2013 made-up data", self.size, url=url)

    def reset_password(self) -> None:
        """Ask in the window itself, so a program that isn't you can't do it unseen."""
        if not self.window or self.window not in webview.windows:
            return
        answer = self.window.create_confirmation_dialog(
            "Reset password",
            "Remove the password? Anyone who can use this computer will be able to open "
            "Keptwise until you set a new one in Settings. Your data isn\u2019t changed.",
        )
        if answer is not True:  # it's -1, not False, if the window has just closed
            return
        try:
            self.session.reset_password()
            self.window.load_url(self.session.open())
        except (OSError, sqlite3.Error) as problem:
            self._say(f"The password is still set: {problem}")

    def _open_window(self) -> webview.Window | None:
        try:
            return create_window("Keptwise", self.size, url=self.session.open())
        except (OSError, sqlite3.Error) as problem:
            return create_window(
                "Keptwise", self.size, page=problem_page(problem, self.session.db_path)
            )

    def _already_open(self) -> bool:
        try:
            return self.session.show_existing()
        except (OSError, sqlite3.Error):
            return False  # opening it will fail too, and say why

    def _window_folder(self) -> Path:
        """Where the window keeps its login and saved pages. Only for you, like your data."""
        folder = self.session.db_path.parent / "window"
        with suppress(OSError):  # then it only forgets the login
            folder.mkdir(parents=True, exist_ok=True)
        storage.make_private(folder)
        return folder

    def _run_in_browser(self) -> None:
        # No window to use, so do the same in the browser. It can't ask you to confirm a
        # reset, so the login page says how to do that in a terminal instead.
        desktop = self.session.desktop
        desktop.show = lambda: _browse(self.session.open())
        desktop.open_demo = lambda: _browse(self.session.open_demo())
        desktop.reset_password = None
        try:
            url = self.session.open(idle_timeout=BROWSER_IDLE)
        except (OSError, sqlite3.Error) as problem:
            page = Path(tempfile.mkdtemp(prefix="keptwise-")) / "problem.html"
            page.write_text(problem_page(problem, self.session.db_path), encoding="utf-8")
            _browse(page.as_uri())
            return
        _browse(url)
        self.session.wait()

    def _say(self, message: str) -> None:
        if self.window:
            self.window.run_js(f"alert({json.dumps(message)})")


def _browse(url: str) -> bool:
    webbrowser.open(url)
    return True


def bring_forward(window: webview.Window) -> None:
    window.show()  # first, as it waits for a window that's still being drawn
    # On Windows, restoring one that isn't minimised would undo "maximise".
    if sys.platform != "win32" or str(window.native.WindowState) == "Minimized":
        window.restore()


def create_window(
    title: str, size: tuple[int, int], *, url: str | None = None, page: str | None = None
) -> webview.Window | None:
    x, y = position(size)
    return webview.create_window(
        title,
        x=x,
        y=y,
        url=url,
        html=page,
        width=size[0],
        height=size[1],
        min_size=(380, min(480, size[1])),
        text_select=True,
        zoomable=True,
    )


def fit(width: int, height: int) -> tuple[int, int]:
    """The window's size on a screen this big."""
    return min(SIZE[0], width), min(SIZE[1], height - BARS)


def position(size: tuple[int, int]) -> tuple[int, int] | tuple[None, None]:
    """The middle of the screen. On Windows, pywebview works that out before our size."""
    if sys.platform != "win32":
        return None, None  # it's right already
    width, height = screen_size()
    return (width - size[0]) // 2, (height - BARS - size[1]) // 2


def screen_size() -> tuple[int, int]:
    """The main screen, in the units the window's size is given in."""
    if sys.platform == "win32":
        # pywebview may answer in unscaled pixels here. These two always agree.
        user32 = ctypes.windll.user32
        scale = user32.GetDpiForSystem() / 96
        return int(user32.GetSystemMetrics(0) / scale), int(user32.GetSystemMetrics(1) / scale)
    # Which one is the main screen isn't said, so allow for the smallest.
    screens = [(screen.width, screen.height) for screen in webview.screens]
    if not screens:
        return SIZE[0], SIZE[1] + BARS
    return min(width for width, _ in screens), min(height for _, height in screens)


def icon() -> Path:
    """Windows closes the app if it's given anything but an .ico."""
    return RESOURCES / ("keptwise.ico" if sys.platform == "win32" else "keptwise-256.png")


def app_version() -> str:
    """The version Briefcase packaged, or the installed package's when run from a clone."""
    for name in ("keptwise-desktop", "keptwise"):
        with suppress(metadata.PackageNotFoundError):
            return metadata.version(name)
    return ""


def can_draw() -> bool:
    """Whether this computer has what the window needs."""
    try:
        renderer = initialize().renderer
    except WebViewException:
        return False
    finally:
        # Some systems switch to the computer's language here. Keptwise reads and writes
        # English month names, so put that part back.
        locale.setlocale(locale.LC_TIME, "C")
    return renderer not in TOO_OLD


def problem_page(problem: Exception, db_path: Path) -> str:
    return f"""<!doctype html><html lang="en-GB"><meta charset="utf-8">
<body style="font: 16px system-ui, sans-serif; margin: 3rem; max-width: 36rem">
<h1>Keptwise couldn\u2019t open</h1>
<p>{html.escape(str(problem))}</p>
<p>Your data is in <code>{html.escape(str(db_path.parent))}</code>. Daily copies are in the
<code>backups</code> folder there.</p>"""


def main() -> None:
    DesktopApp().run()
