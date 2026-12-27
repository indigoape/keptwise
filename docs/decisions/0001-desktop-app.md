# 0001: A desktop app you download and double-click

Status: proposed, for Jamie to approve.

## Why

Installing Keptwise needs a terminal, uv and two commands. Most people who'd use it won't
do that, and showing it to finance bloggers waits on this.

## The layers

| Layer | Filled by |
|---|---|
| Python and the app in one bundle | [Briefcase](https://briefcase.beeware.org/) (BSD) |
| Installers: Mac DMG, Windows MSI, Linux .deb | Briefcase |
| A window to open and close it | [Toga](https://toga.beeware.org/) (BSD), native on each system |
| Pages, charts, file pickers, downloads | the web app as it is, in the normal browser |
| Building on Mac, Windows and Linux | GitHub Actions |
| Hosting the downloads | GitHub releases |
| Gap, ours | `keptwise_desktop`: start the server, open the browser, stop on close |

## Considered

- **PyInstaller** makes the bundle only; each installer would be a further tool.
- **pywebview** would show the pages in its own window, but then file pickers, downloads and
  links behave differently on each system.
- **No window, only a background server:** nothing to click to get it back or to stop it.

## Consequences

- The PyPI package is unchanged. It doesn't include the window or Toga.
- The app and `keptwise serve` use the same data folder, so people can switch.
- The app only joins a Keptwise that's already running if it has the same database, so two
  accounts on one computer never see each other's data.
- The files aren't signed yet, so Mac and Windows warn before the first start. Signing needs
  an account in Jamie's name (a cost on the Mac).
- The Linux file uses the system's Python, so it fits only Ubuntu 24.04 and Linux Mint 22.
  Others use uv.
- The app never goes online by itself, so it can't say when there's an update. **Help >
  Check for updates** opens the download page.

## Exceptions to the Python standards

- **hatchling, not uv_build:** already in place and published with. Look again if it gets in
  the way.
- **ruff's existing rules, not `ALL`,** and no coverage minimum: turning them on is a change
  to the whole code base, separate from this one.
