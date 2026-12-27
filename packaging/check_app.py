"""Check that an installed desktop app has started and works. Used by desktop.yml.

python packaging/check_app.py started   # wait for it, then load pages from it
python packaging/check_app.py stopped   # wait for it to have gone
"""

import sys
import time
import urllib.request

APP = "http://127.0.0.1:8765/"
PATIENCE = 90  # seconds; the first start on a build machine is slow


problem = "nothing tried yet"  # why the last fetch failed


def fetch(path: str) -> str | None:
    global problem
    try:
        with urllib.request.urlopen(APP + path, timeout=5) as response:
            return response.read().decode()
    except OSError as error:
        problem = f"{path}: {error!r}"
        return None


def pages_load() -> bool:
    """A page needs the templates and the database; the style sheet, the static files."""
    global problem
    page = fetch("setup")
    if page is not None and "Set up Keptwise" not in page:
        problem = f"setup: not the expected page, but {page[:200]!r}"
        return False
    return page is not None and bool(fetch("static/app.css"))


def wait_until(up: bool) -> None:
    deadline = time.monotonic() + PATIENCE
    while (fetch("healthz") == "ok") != up:
        if time.monotonic() > deadline:
            sys.exit(f"Keptwise {'did not start' if up else 'is still running'}.")
        time.sleep(1)


if sys.argv[1:] == ["started"]:
    wait_until(up=True)
    # Drawing the window for the first time can keep it too busy to answer for a while.
    deadline = time.monotonic() + PATIENCE
    while not pages_load():
        print(problem, flush=True)
        if time.monotonic() > deadline:
            sys.exit("Keptwise started, but its pages don't load.")
        time.sleep(1)
    print("Keptwise started and its pages load.")
elif sys.argv[1:] == ["stopped"]:
    wait_until(up=False)
    print("Keptwise stopped.")
else:
    sys.exit(__doc__)
