"""The desktop app's window, which shows Keptwise's own pages."""

from __future__ import annotations

import html
import json
import locale
import sqlite3
import webbrowser
from pathlib import Path

import webview
from webview.errors import WebViewException
from webview.guilib import initialize
from webview.menu import Menu, MenuAction

from .session import Session

RELEASES = "https://github.com/indigoape/keptwise/releases/latest"
ICON = Path(__file__).parent / "resources" / "keptwise-256.png"

# Drawn by Internet Explorer's old engine, on Windows without WebView2. Too old for our pages.
TOO_OLD = {"mshtml"}

# In a browser there's no window to close, so stop after this many seconds unused.
BROWSER_IDLE = 30 * 60


class DesktopApp:
    """One window for your own data, and another for the demo if it's asked for."""

    def __init__(self, session: Session | None = None) -> None:
        self.session = session or Session()
        self.session.desktop.show = self.show
        self.session.desktop.open_demo = self.open_demo
        self.window: webview.Window | None = None
        self.demo_window: webview.Window | None = None

    def run(self) -> None:
        """Show Keptwise until its windows are closed."""
        try:
            if self.session.show_existing():
                return
            if not can_draw():
                self._run_in_browser()
                return
            self.window = self._open_window()
            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.start(
                menu=[self._menu()],
                # Remembers "Keep me logged in", next to your data.
                private_mode=False,
                storage_path=str(self.session.db_path.parent / "window"),
                icon=str(ICON),
            )
        finally:
            self.session.close()

    def show(self) -> None:
        """Bring the window to the front."""
        if self.window:
            self.window.restore()
            self.window.show()

    def open_demo(self) -> None:
        """The made-up year, in a window of its own."""
        if self.demo_window in webview.windows:
            self.demo_window.restore()
            self.demo_window.show()
            return
        try:
            url = self.session.open_demo()
        except (OSError, sqlite3.Error) as problem:
            self._say(f"The made-up data couldn\u2019t be opened: {problem}")
            return
        self.demo_window = create_window("Keptwise \u2013 made-up data", url=url)

    def reset_password(self) -> None:
        if not self.window:
            return
        try:
            if not self.session.has_password():
                self._say("There\u2019s no password to remove.")
                return
            if not self.window.create_confirmation_dialog(
                "Reset password",
                "Remove the password? Anyone who can use this computer will be able to open "
                "Keptwise until you set a new one in Settings. Your data isn\u2019t changed.",
            ):
                return
            self.session.reset_password()
            self.window.load_url(self.session.open())
        except (OSError, sqlite3.Error) as problem:
            self._say(f"The password is still set: {problem}")

    def _open_window(self) -> webview.Window | None:
        try:
            return create_window("Keptwise", url=self.session.open())
        except (OSError, sqlite3.Error) as problem:
            return create_window("Keptwise", page=problem_page(problem, self.session.db_path))

    def _run_in_browser(self) -> None:
        webbrowser.open(self.session.open(idle_timeout=BROWSER_IDLE))
        self.session.wait()

    def _menu(self) -> Menu:
        return Menu(
            "Help",
            [
                MenuAction("Try it with made-up data", self.open_demo),
                MenuAction("Reset password\u2026", self.reset_password),
                # Keptwise never goes online by itself, so this opens the download page.
                MenuAction("Check for updates", lambda: webbrowser.open(RELEASES)),
            ],
        )

    def _say(self, message: str) -> None:
        if self.window:
            self.window.run_js(f"alert({json.dumps(message)})")


def create_window(
    title: str, *, url: str | None = None, page: str | None = None
) -> webview.Window | None:
    return webview.create_window(
        title,
        url=url,
        html=page,
        width=1180,
        height=820,
        min_size=(380, 480),
        text_select=True,
        zoomable=True,
    )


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
