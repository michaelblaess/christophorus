# Christophorus

<p align="center">
  <img src="docs/flags/gb.svg" height="13" alt=""> <b>English</b> ·
  <img src="docs/flags/de.svg" height="13" alt=""> <a href="README.de.md">Deutsch</a>
</p>

---

<p align="center">
  <img src="docs/christophorus.png" width="200" alt="Christophorus logo">
</p>

A terminal application for keeping a vehicle logbook (German: *Fahrtenbuch*),
for leased and owned vehicles alike. Christophorus records every trip, keeps the
odometer chain consistent, checks the entries for plausibility and exports
the logbook as Excel, PDF, JSON or Markdown.

The user interface is available in German and English.

Project page: [michaelblaess.github.io/christophorus](https://michaelblaess.github.io/christophorus/)

The name comes from Saint Christopher, the patron saint of travellers and
drivers. In the terminal it is shorter: `christo` starts the same program.
Up to version 1.2.1 the project was called "Death Proof", before that
"fahrtenbuch". On the first start Christophorus picks up settings and logbooks
stored under the old names on its own.

> **Note:** Whether a logbook is accepted for tax purposes is decided solely by
> the tax office. Christophorus does not guarantee that acceptance and does not
> replace tax advice. On first start the program asks you to confirm this notice.

## Features

- **Trips:** date, travel time, destination, purpose, odometer start and end,
  business and private kilometres, category, round trip, fuel in litres.
- **Views:** list per month and per year, calendar, year overview, diary, blocked
  days (blacklist), receipts and working hours.
- **Plausibility checks:** odometer chain, fuel consumption against the vehicle
  data, business trips on weekends and public holidays, suspected duplicate
  entries, yearly share of business kilometres.
  - **Fill-up larger than the tank:** a tank holds more than its rated capacity
    (filler neck and air cushion). Up to a headroom of 10 % above the tank
    capacity a fill-up counts as fine, above it you get a warning, above 20 % an
    error. The headroom can be set from 0 to 20 % in the settings, next to the
    tank capacity.
- **Repair the odometer chain:** rebuilds start and end values chronologically
  without changing the distance of any trip.
- **Export** through a save dialog: Excel with live formulas, PDF in A4 landscape
  for printing, JSON with every field, Markdown table. The format follows the file
  extension.
- **Several logbooks:** each logbook is a folder with its own SQLite database.
  Open, create, back up, or copy the settings of an existing logbook.
- **Settings:** vehicle and lease data, home address, customers, petrol
  stations, shops, tax adviser, restaurants, categories, federal state for
  public holidays, SQLite journal mode (safe for Dropbox and OneDrive).
- **Keyboard:** classic letters or function keys F1 to F10, optional Vim
  navigation in tables, overview on `?`.
- **Anonymize** for screenshots: destinations, purposes, vehicle, number plate
  and folder are replaced in the display. Database and export stay untouched,
  dialogs showing real data are locked while it is on.
- **Themes** from [textual-themes](https://github.com/michaelblaess/textual-themes).

## Videos

Two short videos in German. English subtitles are available on YouTube.

### In the terminal

https://github.com/user-attachments/assets/37707837-3b53-481a-95c4-f9785e1b77ac

<p align="center"><sub><a href="https://youtu.be/ZDfxQLR6h60">Also on YouTube</a></sub></p>

### In the browser

https://github.com/user-attachments/assets/6968e1ce-71cb-4bd6-bf7b-f710c860a50d

<p align="center"><sub><a href="https://youtu.be/x5qNjEN62C0">Also on YouTube</a></sub></p>

## Screenshots

All screenshots show made-up data.

| Month list | Calendar |
|---|---|
| ![Month list](docs/screenshots/en/01-month-list.png) | ![Calendar](docs/screenshots/en/02-calendar.png) |
| **Year overview** | **Plausibility check** |
| ![Year overview](docs/screenshots/en/03-year-overview.png) | ![Plausibility check](docs/screenshots/en/04-plausicheck.png) |
| **New trip** | **Diary** |
| ![New trip](docs/screenshots/en/05-new-trip.png) | ![Diary](docs/screenshots/en/06-diary.png) |

## Installation

### One-click install

The installer downloads the prebuilt package of the latest release. No Python
and no git required. Running it again updates the program, your settings and
logbooks stay untouched.

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/michaelblaess/christophorus/main/install.ps1 | iex
```

**Linux (x86_64) and macOS (Apple Silicon):**

```bash
curl -fsSL https://raw.githubusercontent.com/michaelblaess/christophorus/main/install.sh | bash
```

Afterwards start `christophorus` or the short form `christo`. On Windows open a
new terminal first so the updated PATH takes effect.

### Run without installing (uv)

With [uv](https://docs.astral.sh/uv/) installed (Python 3.12 or newer):

```bash
uvx christophorus
```

Or install it from [PyPI](https://pypi.org/project/christophorus/) with `pip install christophorus`.

### Download manually

Every release on the [Releases page](https://github.com/michaelblaess/christophorus/releases)
contains standalone builds for Windows (x64), Linux (x86_64) and macOS (Apple Silicon).
Unpack the archive and start `christophorus`.

### From source

Requires Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```powershell
# Windows
.\bootstrap.ps1
.\run.ps1
```

```bash
# Linux / macOS
./bootstrap.sh
./run.sh
```

## Usage

```bash
christophorus                 # opens the last logbook, otherwise the start screen
christophorus --year 2024     # start in a specific year
christophorus --lang en       # switch the language (saved for the next start)
christophorus --version
```

## Key bindings

The style is chosen under Settings -> Keyboard. With function keys the letters
stay available, only the log moves from `L` to `F4`.

| Action | Classic | With function keys |
|---|---|---|
| Info | `I` | `F1` |
| Settings | `S` | `F2` |
| Manage logbooks | `V` | `F3` |
| Log on/off | `L` | `F4` / `Alt+L` |
| Refresh | `F5` | `F5` |
| Repair odometer chain | `R` | `F6` |
| New trip | `N` | `F7` |
| Plausibility check | `P` | `F8` |
| Blacklist on/off | `B` | `F9` |
| Export | `E` | `F10` |
| Delete trip | `DEL` | `DEL` |
| Next theme | `T` | `T` |
| Anonymize display | `A` | `A` |
| Previous / next month | `<` / `>` | `<` / `>` |
| Key overview | `?` | `?` |
| Quit | `Q` | `Q` |

Custom bindings go into `config.json` under `keymap_custom`, for example
`{"toggle_log": ["alt+l"]}`.

## Where the data lives

| What | Where |
|---|---|
| Application settings | `~/.christo/config.json` |
| Acceptance of the notice | `~/.christo/disclaimer.json` |
| Logbook | a folder of your choice with `christo.db` and a `belege/` folder for receipts |

## Web interface (preview)

Besides the TUI there is a web interface, built to try out Tabler, Tabulator and FastHTML. It
covers the same ground as the TUI: the trips of a month or a year, a calendar, the year at a
glance, blocked days, receipts, working hours, settings and the export to Excel, PDF, JSON
or Markdown.

```bash
uv sync --extra web
uv run python -m christo.web            # last logbook opened in the TUI
uv run python -m christo.web <folder>   # a specific logbook
```

- **Diary:** short notes per day, with an optional odometer reading, for days when there is no
  time to enter the trips. A note can later be turned into a trip. Notes never affect the odometer
  chain, the checks or the export.
- **It works on the logbook itself**, at the same time as the TUI. Changes on one side show up
  on the other within a few seconds. In the TUI, `w` opens the current month in the browser and
  starts the server if needed.
- **Receipts:** drop photos and PDFs on the "Belege" tab. They land in `belege/<folder>/` next to
  the database (the folder is picked from the file name, e.g. "tanken"), wait in an inbox and are
  then attached to a trip or turned into a new one. The inbox is a list on the left, filterable by
  folder, with the chosen receipt shown large on the right: photos as images, PDFs in the
  browser's own viewer. Files copied into `belege/` by hand can be pulled into the inbox as well.
- **Fuel check:** the "Abgleich" tab puts card payments at petrol stations next to the fuel trips
  and their receipts. The payments are read (read-only) from a local bank export, table
  `tr_export` as written by tr-monitor (`~/.tr-monitor/portfolio.db`, or set `CHRISTO_TR_DB`). A payment without a trip opens
  a prefilled trip dialog, nothing is written until you save it.
- **Reports:** the "Auswertungen" tab compares, per year, the logbook method with the 1 % rule:
  costs by type from the receipts (amount and cost type are set next to each receipt), the
  private share of the kilometres, the 1 % value of the gross list price with the cost cap, and
  the private share at which both come out equal. Not tax advice, the tax adviser decides.
- `--kopie` works on a copy under `~/.christo/web/<name>/` instead, `--neu-kopieren` refreshes it.
- Runs on `127.0.0.1:5056` only, without login, and loads nothing from the internet.
- Colors come from [web-themes](https://github.com/michaelblaess/web-themes), the same themes as
  in the TUI.
- What carried over from building it is written down in [docs/WEB-MUSTER.md](docs/WEB-MUSTER.md)
  (German).

## Development

```bash
uv run poe lint        # ruff
uv run poe typecheck   # mypy strict
uv run poe layers      # import-linter: layer boundaries
uv run poe test        # pytest
```

The core (`services`, `models`) does not import the user interface or Textual.
import-linter enforces this in CI and in the pre-commit hook.

## Tech stack

[Textual](https://textual.textualize.io/), SQLite, [openpyxl](https://openpyxl.readthedocs.io/),
[holidays](https://github.com/vacanza/holidays),
[textual-fspicker](https://github.com/davep/textual-fspicker),
[textual-widgets](https://github.com/michaelblaess/textual-widgets) and
[textual-themes](https://github.com/michaelblaess/textual-themes).

## License

[Apache License 2.0](./LICENSE)

## Author

Michael Blaess
