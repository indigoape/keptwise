# Keptwise

Import last month's bank statement, see where the money went, and know exactly how much
to invest.

Keptwise is a small app that runs on your own computer. Once a month you download your
current account's transactions as a CSV and drop them in. It sorts every transaction,
shows what you kept, and splits that between your investments by the percentages you
choose: "In October, put £755.56 into your index fund and £188.89 into Bitcoin."

Your data never leaves your computer. There are no accounts, no cloud and no bank logins.

> **Not financial advice.** Keptwise does arithmetic with your own figures and the
> percentages you choose. It doesn't recommend what to invest in, and it isn't a
> substitute for advice from a qualified financial adviser.

![The month overview: what you kept, what to invest next month, and a chart of every month](https://raw.githubusercontent.com/indigoape/keptwise/main/docs/screenshots/month-light.png)

> **Built for the UK, for now.** Amounts are in pounds, tax years run 6 April to 5 April,
> and the ISA allowance is tracked. Support for other currencies and tax years is
> planned. If you'd like it for your country, see [Contributing](https://github.com/indigoape/keptwise/blob/main/CONTRIBUTING.md).

## Install it

Download the file for your computer and open it. There's nothing else to install.

| | Download | Then |
|---|---|---|
| **Mac** | [Keptwise-mac.dmg](https://github.com/indigoape/keptwise/releases/latest/download/Keptwise-mac.dmg) | Open it and drag Keptwise into Applications |
| **Windows** | [Keptwise-windows.msi](https://github.com/indigoape/keptwise/releases/latest/download/Keptwise-windows.msi) | Open it and follow the steps |
| **Ubuntu 24.04, Linux Mint 22** | [Keptwise-linux.deb](https://github.com/indigoape/keptwise/releases/latest/download/Keptwise-linux.deb) | Open it and choose Install |

Start Keptwise like any other app. A small window appears and Keptwise opens in your web
browser. Close the window when you're done. To look around first, choose **Try it with
made-up data**: it's kept apart from your own.

### The first time you open it

Your computer will warn you that it doesn't know who made Keptwise. That's because the
files aren't signed yet, which needs a paid or approved developer account. Only carry on if
you downloaded it from the links above.

- **Mac:** open Keptwise and close the warning. Then open **System Settings**, choose
  **Privacy & Security**, scroll down and choose **Open Anyway**.
- **Windows:** if you see "Windows protected your PC", choose **More info**, then **Run
  anyway**.

### Updating

In the Keptwise window, choose **Help**, then **Check for updates**. Download the new file and
install it over the old one. Your data stays where it is.

### With a terminal, on any system

If you use [uv](https://docs.astral.sh/uv/), try Keptwise with made-up data, or install it:

```sh
uvx keptwise demo

uv tool install keptwise
keptwise serve
```

Update it later with `uv tool upgrade keptwise`. `pipx install keptwise` works too. The app
and the commands use the same data, so you can switch between them.

The demo uses its own database, on port 8766, so it never mixes with your data. Run it
again any time to start it afresh, and stop it with `keptwise stop --port 8766`.

### Setting up

The first time, a short setup asks for your bank, what you invest in and whether you want a
password (all optional), then you import your first statement.

## How it works

Every transaction lands in one of four groups:

| Group | What's in it |
|---|---|
| **Regulars** | Income and fixed bills: wages, rent, council tax, energy, phone… |
| **Cash** | Cash machines, and transfers between your own accounts |
| **Investments** | Payments to the platforms you invest with |
| **Ad hoc** | Everything else: groceries, eating out, shopping, trips… |

**Kept** is the net of Regulars, Cash and Ad hoc: what your balance did before you
invested. Next month, that's split between your investments by percentage. If a month
ran over, it tells you there's nothing to invest.

## Each month

1. Download last month's transactions from your bank as a CSV.
2. Choose **Import statement** and drop the file in.
3. If anything wasn't categorised, the import page links straight to it. Pick a category
   and accept the offer to make it a rule.
4. Open the month's overview. It says what you kept and how much to put into each
   investment.

## Features

- **Import from most UK banks.** Lloyds, Halifax and Bank of Scotland CSVs work as they
  are. The importer also recognises the column layouts that Monzo, Starling, Nationwide
  and others use. Overlapping statements are fine: duplicates are skipped.
- **Automatic categories.** A starter set of rules covers common UK billers and chains.
  When you categorise something by hand, the app offers to remember it for next time.
- **Month overview.** What you kept and what to invest, a chart of every month, how the
  four groups add up, your bills, and ad hoc spending by category.
- **Worth a look.** It points out a bill that hasn't gone out, a fixed bill whose price
  changed, or spending well above or below normal, judged against your own last 12
  months.
- **Investments.** Planned against actually invested, month by month, with links to log
  in to each platform.
- **Tax years.** Totals for each April-to-April year, your ISA allowance used and left,
  and every payment to each platform as a CSV for your records.
- **Monthly reminder.** One click adds a repeating Apple Calendar or Outlook event, and a
  banner tells you exactly which dates to download.
- **Safe.** Automatic daily backups, and a backup before every upgrade.
- **Light and dark mode,** and it works on a phone-sized screen.

| Tax year and ISA allowance | Rules with a live preview |
|---|---|
| ![Tax year page](https://raw.githubusercontent.com/indigoape/keptwise/main/docs/screenshots/tax-year.png) | ![Rules page](https://raw.githubusercontent.com/indigoape/keptwise/main/docs/screenshots/rules.png) |

| Dark mode | On a phone |
|---|---|
| ![Dark mode](https://raw.githubusercontent.com/indigoape/keptwise/main/docs/screenshots/month-dark.png) | ![Phone layout](https://raw.githubusercontent.com/indigoape/keptwise/main/docs/screenshots/phone.png) |

All screenshots use the made-up data from `keptwise demo`.

## Where your data is kept

Your data goes in your user data folder:

- macOS: `~/Library/Application Support/Keptwise`
- Linux: `~/.local/share/keptwise`
- Windows: `%APPDATA%\Keptwise`

If you run Keptwise from a clone of this repository instead, it uses `data/keptwise.db`
inside that folder, and so does double-clicking `Keptwise.command` there on a Mac. To move
that data to the app, close Keptwise and copy the file to the folder above.

Settings shows the exact path. Set `KEPTWISE_DB=/path/to/file.db` to choose your own.
Daily backups go in a `backups` folder next to the database, and the newest 30 are kept.

## Command line

```sh
keptwise serve                      # start and open the app
keptwise serve --idle-timeout 60    # stop after an hour unused
keptwise import statement.csv       # import without the app
keptwise summary                    # latest month in the terminal
keptwise summary 2026-06            # a specific month
keptwise recategorise               # re-apply rules to everything
keptwise stop                       # stop an app running in the background
keptwise password                   # set or change the password (or reset a forgotten one)
keptwise password --remove          # go back to no password
keptwise demo                       # try it with made-up data
```

From a clone of this repository, put `uv run` in front of each command.

## Security

Keptwise is a single-user app for your own computer. It only accepts connections from
that computer, so other devices on your network can't reach it. If other people use your
computer, add a password in Settings. See [SECURITY.md](https://github.com/indigoape/keptwise/blob/main/SECURITY.md).

## Why no direct bank connection?

UK banks only share account data with FCA-authorised providers. The free options for
individuals either don't cover UK banks or are closed to new users, and the rest are paid
business products. Downloading a CSV once a month keeps the app free, private and
independent of any third party.

## Development

```sh
git clone https://github.com/indigoape/keptwise.git
cd keptwise
uv run pytest                      # tests
uvx prek run --all-files           # lint, format and type checks
uv run keptwise serve --debug      # auto-reload while editing
```

It's deliberately small, with few dependencies: Flask and Click, SQLite from Python's
standard library, and charts drawn on the server as SVG. There's no JavaScript build step,
and it works offline.

```
src/keptwise/
  importer.py     CSV parsing (bank column detection) and duplicate detection
  rules.py        rule matching and categorisation
  seed.py         starter categories and rules for new databases
  investments.py  investment platforms, split and statement text
  reports.py      monthly summaries, the investment plan, tax years
  insights.py     normal ranges, unusual months, missing or changed bills
  categories.py   merging categories
  money.py        pence and pounds formatting
  dates.py        date formatting that works on every system
  demo.py         the made-up year behind `keptwise demo`
  db.py           SQLite schema, migrations and backups
  server.py       the local web server, shared by the command line and the app
  cli.py          command line
  web/            Flask app: views, templates, CSS, SVG charts
src/keptwise_desktop/
                  the desktop app's window, packaged with Briefcase
tests/            pytest suite with made-up statements
```

Contributions are welcome, especially support for more banks. See
[CONTRIBUTING.md](https://github.com/indigoape/keptwise/blob/main/CONTRIBUTING.md).

## Licence

Copyright © 2026 Jamie Baxter.

Keptwise is free software: you can redistribute it and/or modify it under the terms of
the [GNU General Public License](https://github.com/indigoape/keptwise/blob/main/LICENSE), version 3 or (at your option) any later
version. It comes with no warranty.

In short, you can use, change and share it, even commercially, as long as anything you
distribute stays under the GPL with its source code available.
