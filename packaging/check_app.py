"""Check that an installed desktop app has started and works. Used by desktop.yml.

python packaging/check_app.py started   # wait for it, then load pages from it
python packaging/check_app.py stopped   # wait for it to have gone
"""

import sys
import time
import urllib.request

APP = "http://127.0.0.1:8765/"
PATIENCE = 90  # seconds; the first start on a build machine is slow


def fetch(path: str) -> str | None:
    try:
        with urllib.request.urlopen(APP + path, timeout=5) as response:
            return response.read().decode()
    except OSError:
        return None


def wait_until(up: bool) -> None:
    deadline = time.monotonic() + PATIENCE
    while (fetch("healthz") == "ok") != up:
        if time.monotonic() > deadline:
            sys.exit(f"Keptwise {'did not start' if up else 'is still running'}.")
        time.sleep(1)


if sys.argv[1:] == ["started"]:
    wait_until(up=True)
    # A page needs the templates and the database; the style sheet needs the static files.
    if "Set up Keptwise" not in (fetch("setup") or "") or not fetch("static/app.css"):
        sys.exit("Keptwise started, but its pages don't load.")
    print("Keptwise started and its pages load.")
elif sys.argv[1:] == ["stopped"]:
    wait_until(up=False)
    print("Keptwise stopped.")
else:
    sys.exit(__doc__)
