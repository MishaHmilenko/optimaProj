# OptimaProj — characters catalog & text game

OOP course project, practicals 13–18: CLI, business logic, persistence, GUI, deployment, finalization.
Latest release: **[v1.0.2](https://github.com/MishaHmilenko/optimaProj/releases/tag/v1.0.2)** (Windows, macOS, Linux).

Design document: **[DESIGN.md](DESIGN.md)** (Software Design Document template, in Ukrainian):

| Section | Content |
|---|---|
| 1–2 | Purpose, scope, terms, system overview and context |
| 3 | Architecture: layers, decomposition, sequence diagram, design rationale |
| 4 | Data design: entities, files, data dictionary |
| 5 | Components: business logic and all game formulas (5.1), persistence (5.2), CLI (5.3), GUI (5.4) |
| 6 | User interface: commands, screens, controls |
| 7 | **Requirements matrix** — every requirement of the assignment → implementation → tests |
| 8 | Appendices: tests, build and deployment, limitations, history |

Earlier practicals: [BEHAVIORAL_PATTERNS.md](BEHAVIORAL_PATTERNS.md) (11), [PATTERNS.md](PATTERNS.md) (9),
[FILEMAN.md](FILEMAN.md) (12, `python3 files.py`).

## Install

**Ready-made programs (no Python needed)** — download from
[Releases](https://github.com/MishaHmilenko/optimaProj/releases/latest):

| OS | File | Start |
|---|---|---|
| Windows 10/11 x64 | `OptimaProj-<ver>-windows-x64.zip` | unzip → `OptimaProj\OptimaProj.exe` (keep `_internal\` next to it); SmartScreen: *More info → Run anyway* |
| macOS 12+ Apple Silicon | `OptimaProj-<ver>-macos-arm64.zip` | unzip → move `OptimaProj.app` to Applications; first start: right-click → *Open* (unsigned app) |
| Linux x64 | `OptimaProj-<ver>-linux-x64.zip` | unzip → `./OptimaProj/OptimaProj` (needs libEGL, libxkbcommon, fontconfig) |

Each archive also has `optimaproj-cli/` — the console version without Qt.

**As a Python package** (Python 3.11+; pipx keeps it in its own environment):

    pipx install "optimaproj[gui] @ git+https://github.com/MishaHmilenko/optimaProj.git"
    optimaproj-gui                 # window
    optimaproj --chars --offline   # console

**From source** (development):

    git clone https://github.com/MishaHmilenko/optimaProj.git && cd optimaProj
    python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt                         # PyQt6 + pytest
    python3 main.py --gui --offline

**Build the release yourself** (on the OS you build for; PyInstaller cannot cross-compile):

    pip install -r requirements.txt pyinstaller build
    python scripts/build_release.py --packages     # -> release/*.zip, *.whl, *.tar.gz, SHA256SUMS

Pushing a tag `vX.Y.Z` runs `.github/workflows/release.yml`: builds and tests Windows, macOS and
Linux programs and publishes them as a GitHub Release.

## Run

    pip install -r requirements.txt            # PyQt6 (GUI) + pytest
    python3 main.py --gui --offline            # graphical window: character cards + game console
    python3 main.py                            # choose a mode in a dialog
    python3 main.py --chars                    # live API: https://genshin.jmp.blue
    python3 main.py --chars --offline          # bundled samples in samples/genshin (no network)
    python3 main.py --chars --offline db chars # run one command and exit
    python3 main.py --chars --continue         # continue from the last save (with the unfinished battle)
    python3 main.py --text                     # structured text documents
    python3 main.py --version

Other options: `--load SLOT|PATH` (load a save at start), `--home DIR` (keep data and cache in one
folder), `--saves DIR` (saves only), `--no-autosave`, `--seed N` (reproducible stats and enemy moves),
`--config PATH` (game rules, e.g. `config/game.json`).

Files go to the OS application folders (DESIGN.md 5.2.2): saves in
`~/Library/Application Support/OptimaProj` / `%LOCALAPPDATA%\OptimaProj` / `~/.local/share/optimaproj`,
portraits and API responses in the matching cache folder.

## Commands (characters mode) — `help` / `help <command>` inside the program

| Category | Commands |
|---|---|
| Information | `ls [char\|item\|ability]`, `show <id>`, `card <id>`, `sheet <id> [--toc] [--format …]`, `stats` |
| Actions | `create <char\|item\|ability>` (dialog), `add <char> <item\|ability>`, `act …`, `undo`, `rm <id>` |
| Remote database | `db refresh`, `db chars`, `db weapons`, `db show <char\|weapon> <slug>`, `db card <slug>`, `db create <slug>`, `db equip <char> <weapon>`, `db images <slug…>\|--all [--kind …]`, `db cache [--clear] [--prune MB]` |
| Saves | `save [slot\|path]`, `load [slot\|path]`, `continue`, `saves [--delete slot]`, `import <profiles.json>` (custom characters, see `samples/profiles/heroes.json`) |
| Text game | `game roster`, `game start [--team c1,c2] [--enemies c3\|random]`, `game resume [slot]`, `game results`, `game log`, `game config` |
| In battle (`battle>`) | `status`, `attack [#]`, `skill <#\|name> [#]`, `heal [#]`, `defend`, `history [--last n\|--turn n]`, `flee`, `save`, `back` |
| Everywhere | `help`, `back`, `exit` |

Recorded sessions (input and output) are in `usage/`:

    python3 main.py --chars --offline --seed 13 < usage/catalog_session.txt
    python3 main.py --chars --offline --seed 5 --saves /tmp/saves < usage/battle_session.txt
    python3 main.py --chars --offline --seed 5 --home /tmp/demo < usage/persistence_session_1.txt
    python3 main.py --chars --offline --seed 5 --home /tmp/demo < usage/persistence_session_2.txt   # 2nd run

## GUI

![Catalog](docs/gui/catalog.png)

![Game](docs/gui/game.png)

## Tests

    python3 -m pytest -q     # 446 tests; CI runs them on Windows, macOS and Linux

## Layers

    core/      game: combat formulas, effects, speed timeline, turns, battle loop, GameConfig,
               CharacterProfile; text system
    infra/     HTTP clients (+ disk cache of API responses), ImageCache, AppPaths, atomic file writes,
               Genshin API client + DTOs, IRenderer/IRenderable, IDisplayer
    services/  GenshinService (cached facade), mapper DTO -> CharacterProfile, CharacterCard (GUI view model)
    data/      JSON persistence: save slots (catalog + battle), results, game config, custom profiles
    gui/       viewmodels/ (MVVM, no Qt), qt/ (PyQt6 views: catalog cards, game console + saves)
    cli/       framework/ (CLI facade, Args, Command, strategies, CLIGraphic, ConsoleRenderer),
               strategies/ (command categories), app.py (composition root)
    fileman/   full-screen file manager (practical 12)
    tests/     pytest suite

## API note

API: https://genshin.jmp.blue (https://github.com/genshindev/api). It has no base stats,
so HP / armor / attack are rolled from a range depending on rarity (services/stat_generator.py).
Resist, speed and crit chance are rolled the same way. Weapon base attack becomes an attack
bonus (baseAttack // 5). Talents: see DESIGN.md, section 5.1. The public API is sometimes
down (HTTP 521) — use `--offline` then.
