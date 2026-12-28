"""What the desktop app does behind its buttons, without a window."""

import socket
import sqlite3
import threading
import urllib.request
from pathlib import Path

import pytest

from keptwise import auth, server
from keptwise import db as storage
from keptwise.web import Desktop, create_app
from keptwise_desktop.session import Session


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read().decode()


@pytest.fixture
def session(tmp_path):
    made = Session(
        tmp_path / "keptwise.db", port=server.choose_port(0), demo_port=server.choose_port(0)
    )
    yield made
    made.close()


def test_open_starts_keptwise_and_creates_the_database(session, tmp_path):
    url = session.open()
    assert "Set up Keptwise" in fetch(url)
    assert (tmp_path / "keptwise.db").exists()


def test_opening_again_uses_the_same_server(session):
    assert session.open() == session.open()


def test_opens_again_after_being_stopped(session):
    url = session.open()
    urllib.request.urlopen(urllib.request.Request(url + "shutdown", method="POST")).close()
    session._main.wait()
    assert "Set up Keptwise" in fetch(session.open())


def test_uses_keptwise_already_running_with_the_same_data(tmp_path):
    db, port = tmp_path / "keptwise.db", server.choose_port(0)
    other = server.LocalServer(create_app(db), port=port)
    other.start()
    session = Session(db, port=port)
    try:
        assert session.open() == other.url
        session.close()
        assert other.running  # closing the window leaves the other one alone
    finally:
        other.stop()
        other.wait()


def test_never_opens_someone_elses_data(tmp_path):
    """Another account on this computer may already be using the usual port."""
    port = server.choose_port(0)
    other = server.LocalServer(create_app(tmp_path / "theirs.db"), port=port)
    other.start()
    session = Session(tmp_path / "mine.db", port=port)
    try:
        url = session.open()
        assert url != other.url
        assert server.is_serving(url, tmp_path / "mine.db")
    finally:
        session.close()
        other.stop()
        other.wait()


def test_demo_is_kept_apart_from_your_data(session, tmp_path):
    url = session.open_demo()
    assert url != session.open()
    assert server.is_serving(url, tmp_path / "demo.db")
    conn = storage.connect(tmp_path / "keptwise.db")
    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0
    conn.close()


def test_reset_password(session, tmp_path):
    conn = storage.connect(tmp_path / "keptwise.db")
    auth.set_password(conn, "correct horse")
    session.reset_password()
    assert not auth.has_password(conn)
    conn.close()


def test_the_pages_cannot_control_a_window_there_isnt(session, tmp_path):
    """In a browser, or for the demo's own pages."""
    client = create_app(tmp_path / "browser.db").test_client()
    for path in ("show", "demo", "reminder", "reset-password"):
        assert client.post(f"/desktop/{path}").status_code == 404
    assert "made-up data" not in client.get("/setup").get_data(as_text=True)


def test_reminder_opens_in_the_computers_calendar(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("click.launch", opened.append)
    client = create_app(tmp_path / "k.db", desktop=Desktop()).test_client()
    assert client.post("/desktop/reminder").status_code == 204
    assert "BEGIN:VCALENDAR" in Path(opened[0]).read_text()


def test_close_stops_everything(session):
    urls = [session.open(), session.open_demo()]
    session.close()
    assert not any(server.is_running(url) for url in urls)


def test_demo_never_replaces_your_data_whatever_its_called(tmp_path):
    db = tmp_path / "demo.db"
    session = Session(db, port=server.choose_port(0), demo_port=server.choose_port(0))
    try:
        session.open()
        conn = storage.connect(db)
        with conn:
            storage.set_setting(conn, "bank_name", "Mine")
        session.open_demo()
        assert storage.get_setting(conn, "bank_name") == "Mine"
        assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0
        conn.close()
    finally:
        session.close()


def test_moves_on_when_another_program_has_the_port(tmp_path):
    """Something that isn't a web server at all."""
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]

        def answer():
            while True:
                try:
                    client, _ = other.accept()
                except OSError:
                    return
                with client:
                    client.recv(1024)
                    client.sendall(b"SSH-2.0-x\r\n")

        threading.Thread(target=answer, daemon=True).start()
        session = Session(tmp_path / "keptwise.db", port=port)
        try:
            assert "Set up Keptwise" in fetch(session.open())
        finally:
            session.close()


def test_is_found_again_when_the_usual_port_was_taken(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as other_program:
        port = other_program.getsockname()[1]
        first = Session(tmp_path / "keptwise.db", port=port)
        shown = []
        first.desktop.show = lambda: shown.append(True) or True
        try:
            url = first.open()
            second = Session(tmp_path / "keptwise.db", port=port)
            assert second.show_existing()
            assert second.open() == url
            assert shown == [True]
        finally:
            first.close()


def test_opens_even_if_it_cannot_note_where(session, monkeypatch):
    def locked(_url):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(session, "_remember", locked)
    assert "Set up Keptwise" in fetch(session.open())


def test_waits_for_a_closing_app_then_starts_afresh(tmp_path):
    db, port = tmp_path / "keptwise.db", server.choose_port(0)
    closing = Session(db, port=port)
    closing.desktop.show = lambda: False
    closing.open()
    timer = threading.Timer(0.5, closing.close)
    timer.start()
    afresh = Session(db, port=port)
    assert not afresh.show_existing()
    try:
        assert "Set up Keptwise" in fetch(afresh.open())
        assert afresh._main
    finally:
        timer.join()
        afresh.close()
