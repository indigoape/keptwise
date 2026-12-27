"""The desktop window. Keptwise itself opens in your web browser."""

from __future__ import annotations

import asyncio
import locale
import sqlite3
import webbrowser
from collections.abc import Callable

import toga
from toga.style import Pack

from .session import Session

RELEASES = "https://github.com/indigoape/keptwise/releases/latest"


class KeptwiseApp(toga.App):
    """One small window: open Keptwise, try the demo, or close it to stop."""

    session: Session

    def startup(self) -> None:
        self.open_button = toga.Button(
            "Open Keptwise", on_press=self._open, style=Pack(margin_top=16)
        )
        self.demo_button = toga.Button(
            "Try it with made-up data", on_press=self._open_demo, style=Pack(margin_top=8)
        )
        self.commands.add(
            # Toga's types say a command returns a bool, but it ignores what's returned.
            toga.Command(
                self._check_for_updates,  # ty: ignore[invalid-argument-type]
                "Check for updates",
                group=toga.Group.HELP,
                section=1,
            ),
            toga.Command(
                self._reset_password,  # ty: ignore[invalid-argument-type]
                "Reset password\u2026",
                group=toga.Group.HELP,
                section=1,
            ),
        )
        window = toga.MainWindow(title="Keptwise", size=(400, 230))
        window.content = toga.Box(
            style=Pack(direction="column", margin=20),
            children=[
                toga.Label("Keptwise", style=Pack(font_size=15, font_weight="bold")),
                toga.Label(
                    "It opens in your web browser. Keep this window open\n"
                    "while you use it, and close it when you\u2019re done.",
                    style=Pack(margin_top=8),
                ),
                self.open_button,
                self.demo_button,
            ],
        )
        self.main_window = window
        window.show()

    def on_running(self) -> None:
        self._show(self.session.open)

    def on_exit(self) -> bool:
        self.session.close()
        return True

    def show_problem(self, problem: Exception) -> None:
        dialog = toga.ErrorDialog(
            "Keptwise couldn\u2019t open",
            f"{problem}\n\nYour data is in {self.session.db_path.parent}",
        )
        self._dialog = asyncio.ensure_future(self.dialog(dialog))

    def _show(self, start: Callable[[], str]) -> None:
        try:
            url = start()
        except (OSError, sqlite3.Error) as problem:
            self.show_problem(problem)
        else:
            webbrowser.open(url)

    def _open(self, _widget: toga.Widget) -> None:
        self._show(self.session.open)

    def _open_demo(self, _widget: toga.Widget) -> None:
        self._show(self.session.open_demo)

    def _check_for_updates(self, _command: toga.Command) -> None:
        """Keptwise never goes online by itself, so this opens the download page."""
        webbrowser.open(RELEASES)

    async def _reset_password(self, _command: toga.Command) -> None:
        sure = await self.dialog(
            toga.ConfirmDialog(
                "Reset password",
                "Remove the password? Anyone who can use this computer will be able to open "
                "Keptwise until you set a new one in Settings. Your data isn\u2019t changed.",
            )
        )
        if not sure:
            return
        try:
            removed = self.session.reset_password()
        except (OSError, sqlite3.Error) as problem:
            # Toga's types wrongly say the answer has to be awaited too, here and below.
            await self.dialog(  # ty: ignore[unused-coroutine]
                toga.ErrorDialog(
                    "The password is still set", f"It couldn\u2019t be removed: {problem}"
                )
            )
            return
        message = "Password removed." if removed else "There\u2019s no password to remove."
        await self.dialog(  # ty: ignore[unused-coroutine]
            toga.InfoDialog("Reset password", message)
        )


def build(session: Session | None = None) -> KeptwiseApp:
    KeptwiseApp.session = session or Session()
    app = KeptwiseApp(
        "Keptwise",
        "dev.indigoape.keptwise-desktop",
        app_name="keptwise-desktop",
    )
    # Toga switches to the computer's language. Keptwise reads and writes English month
    # names, so put that part back.
    locale.setlocale(locale.LC_TIME, "C")
    return app


def main() -> None:
    build().main_loop()
