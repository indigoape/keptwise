# 0001: A desktop app you download and double-click

Status: approved by Jamie, 28 December 2026.

## Why

Installing Keptwise needs a terminal, uv and two commands. Most people who'd use it won't
do that, and showing it to finance bloggers waits on this.

## The layers

| Layer | Filled by |
|---|---|
| Python and the app in one bundle | [Briefcase](https://briefcase.beeware.org/) (BSD) |
| Installers: Mac DMG, Windows MSI, Linux .deb | Briefcase |
| Its own window, file pickers, downloads | [pywebview](https://pywebview.flowrl.com/) (BSD), using each system's own web view |
| Pages and charts | the web app as it is |
| Building on Mac, Windows and Linux | GitHub Actions |
| Hosting the downloads | GitHub releases |
| Gap, ours | `keptwise_desktop`: start the server, show the window, stop on close |

## Considered

- **PyInstaller** makes the bundle only; each installer would be a further tool.
- **A small control window, with the pages in the normal browser.** Built first. It worked,
  but it's two windows for one app, and closing the wrong one is easy.
- **Toga's web view** has no downloads.
- **Electron or Tauri** would add a second language and, for Electron, a whole browser to
  download and keep up to date.

## Consequences

- The PyPI package is unchanged. It doesn't include the window or pywebview.
- The app and `keptwise serve` use the same data folder, so people can switch.
- Windows 10 without Microsoft's WebView2, or Linux without WebKit, can't draw the pages.
  Keptwise then opens in the browser and stops after 30 minutes unused.
- Resetting a password, updates and the made-up data are in the pages, not a menu: menus
  don't show on every Linux desktop.
- Starting the app again brings its window to the front.
- The app only joins a Keptwise that's already running if it has the same database, so two
  accounts on one computer never see each other's data.
- The files aren't signed yet, so Mac and Windows warn before the first start. Signing needs
  an account in Jamie's name (a cost on the Mac).
- The Linux file uses the system's Python, so it fits only Ubuntu 24.04 and Linux Mint 22.
  Others use uv.
- The app never goes online by itself, so it can't say when there's an update. **Check
  for updates** in Settings opens the download page.

## Exceptions to the Python standards

- **hatchling, not uv_build:** already in place and published with. Look again if it gets in
  the way.
- **ruff's existing rules, not `ALL`,** and no coverage minimum: turning them on is a change
  to the whole code base, separate from this one.
