"""Composition root: the only place that decides which implementations
are used (real API or offline samples, console, file locations) and
which strategies the CLI facade is parametrised with.

    python3 main.py                         ask for a mode in a dialog
    python3 main.py --chars [--offline]     characters catalog + game
    python3 main.py --text                  structured text editor
    python3 main.py --chars --offline ls    run one command and exit
    python3 main.py --chars --continue      continue from the last save
    python3 main.py --gui [--offline]       graphical window (PyQt6)

Files live in the OS application folders (see infra/app_paths.py);
`--home DIR` keeps everything in one folder instead.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from core.game import DEFAULT_CONFIG, Game
from data import BattleRepository, ConfigRepository, Repository, ResultsRepository, SaveRepository
from infra import (AppPaths, CachingHttpClient, FileHttpClient, GenshinApiClient, IHttpClient, ImageCache,
                   UrllibHttpClient, __version__, resource)

from .autosave import Autosaver
from services import GenshinMapper, GenshinService, StatGenerator

from .framework import CLI, CommandError, IConsole
from .state import Catalog, CharactersContext
from .strategies import (
    CatalogActionStrategy,
    CatalogInfoStrategy,
    DatabaseStrategy,
    GameStrategy,
    StorageStrategy,
)
from .text_cli import TextDocumentStrategy, TextNavigator

SAMPLES_DIR = resource("samples", "genshin")
MODES = {"chars": "characters catalog and text game", "text": "structured text document",
         "gui": "graphical window (cards + game)"}


def build_genshin_service(offline: bool, rng: random.Random | None = None,
                          paths: AppPaths | None = None) -> tuple[GenshinService, CachingHttpClient | None]:
    """Offline: samples from the repo. Online: urllib behind a disk cache
    of JSON responses. Portraits always go through the ImageCache."""
    paths = paths or AppPaths.default()
    api_cache = None
    if offline:
        http: IHttpClient = FileHttpClient(str(SAMPLES_DIR))
        image_http: IHttpClient = http
    else:
        image_http = UrllibHttpClient()
        http = api_cache = CachingHttpClient(image_http, paths.api_cache)
    service = GenshinService(GenshinApiClient(http), GenshinMapper(StatGenerator(rng or random.Random())),
                             ImageCache(image_http, paths.images))
    return service, api_cache


def build_characters_cli(console: IConsole | None = None, *, offline: bool = False,
                         service: GenshinService | None = None, save_dir: str | None = None,
                         rng: random.Random | None = None, config_path: str | None = None,
                         paths: AppPaths | None = None, autosave: bool = True) -> tuple[CLI, CharactersContext]:
    cli = CLI(console)
    paths = paths or AppPaths.default()
    saves_dir = Path(save_dir) if save_dir else paths.saves
    config = ConfigRepository().load(config_path) if config_path else DEFAULT_CONFIG
    api_cache = None
    if service is None:
        service, api_cache = build_genshin_service(offline, rng, paths)
    ctx = CharactersContext(
        catalog=Catalog(),
        game=Game(cli.as_displayer()),
        repository=Repository(),
        service=service,
        battles=BattleRepository(),
        results=ResultsRepository(str(saves_dir / "results.json")),
        saves=SaveRepository(saves_dir),
        api_cache=api_cache,
        config=config,
        config_path=config_path or "",
    )
    cli.use_strategy(CatalogInfoStrategy(ctx))
    cli.use_strategy(CatalogActionStrategy(ctx))
    cli.use_strategy(DatabaseStrategy(ctx))
    cli.use_strategy(StorageStrategy(ctx, rng))
    cli.use_strategy(GameStrategy(ctx, rng))
    if autosave:
        cli.on_command(Autosaver(ctx))
    return cli, ctx


def build_text_cli(console: IConsole | None = None) -> tuple[CLI, TextNavigator]:
    cli = CLI(console)
    nav = TextNavigator()
    cli.use_strategy(TextDocumentStrategy(nav, Repository()))
    return cli, nav


def _offer_save(cli: CLI, ctx: CharactersContext) -> None:
    if not ctx.catalog.dirty or not cli.console.interactive:
        return
    try:
        if cli.dialog.confirm(f"Progress is autosaved. Also save to slot '{ctx.default_slot}'?", default=True):
            cli.exec_command("save")
    except CommandError:
        pass


def parse_startup(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="optimaproj", description="Characters catalog / text game")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--chars", "--characters", "-c", dest="mode", action="store_const", const="chars")
    group.add_argument("--text", "-t", dest="mode", action="store_const", const="text")
    group.add_argument("--gui", "-g", dest="mode", action="store_const", const="gui",
                       help="graphical window (PyQt6): character cards + game console")
    parser.add_argument("--offline", action="store_true", help="use bundled samples instead of the API")
    parser.add_argument("--load", metavar="SLOT|PATH", help="load a save at start")
    parser.add_argument("--continue", dest="resume", action="store_true",
                        help="continue from the last save (with its unfinished battle)")
    parser.add_argument("--home", metavar="DIR", help="keep all data and cache in this folder")
    parser.add_argument("--saves", metavar="DIR", help="folder for saves and results (default: app data folder)")
    parser.add_argument("--no-autosave", dest="autosave", action="store_false", help="turn autosave off")
    parser.add_argument("--self-test", metavar="PNG", help=argparse.SUPPRESS)  # GUI: screenshot and quit
    parser.add_argument("--seed", type=int, help="random seed (reproducible stats and enemy moves)")
    parser.add_argument("--config", metavar="PATH", help="game rules JSON (e.g. config/game.json)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="run one command and exit")
    return parser.parse_args(argv)


def choose_mode(cli: CLI) -> str:
    cli.info("No mode selected at startup (use --chars or --text).")
    labels = [f"{key} — {text}" for key, text in MODES.items()]
    return cli.dialog.choose("Mode", labels).split(" ")[0]


def _utf8_output() -> None:
    """Windows writes pipes/files in the ANSI code page (cp1252), which
    cannot encode ✓, ★ or Ukrainian text: use UTF-8 there and never crash
    on an unencodable character. (A no-op for the GUI build, which has no
    stdout.)"""
    import sys
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def main(argv: list[str] | None = None, console: IConsole | None = None) -> int:
    import sys
    if console is None:
        _utf8_output()
    options = parse_startup(sys.argv[1:] if argv is None else argv)
    mode = options.mode
    if mode is None:
        try:
            mode = choose_mode(CLI(console))
        except CommandError as exc:
            print(exc)
            return 1

    if mode == "gui":
        try:
            from gui.qt.app import run_gui
        except ImportError as exc:
            print(f"The GUI needs PyQt6: pip install PyQt6 ({exc})")
            return 1
        return run_gui(offline=options.offline, home=options.home, seed=options.seed,
                       config_path=options.config, saves=options.saves, autosave=options.autosave,
                       resume=options.resume, self_test=options.self_test)

    if mode == "text":
        cli, _ = build_text_cli(console)
        if options.command:
            return 0 if cli.exec_command(" ".join(options.command)) else 1
        cli.run("=== Text document ===")
        return 0

    rng = random.Random(options.seed) if options.seed is not None else None
    paths = AppPaths.under(options.home) if options.home else AppPaths.default()
    try:
        cli, ctx = build_characters_cli(console, offline=options.offline, save_dir=options.saves, rng=rng,
                                        config_path=options.config, paths=paths, autosave=options.autosave)
    except (OSError, ValueError) as exc:
        print(f"Cannot load game config: {exc}")
        return 1
    if options.load:
        cli.exec_command(f'load "{options.load}"')
    if options.resume:
        cli.exec_command("continue")
    if options.command:
        return 0 if cli.exec_command(" ".join(_quote(t) for t in options.command)) else 1
    source = "offline samples" if options.offline else "https://genshin.jmp.blue"
    banner = cli.style(f"=== Characters catalog & text game (database: {source}) ===", "bold")
    if not options.resume and not options.load:
        latest = ctx.saves.latest()
        if latest is not None:
            banner += (f"\nLast save: '{latest.slot}' {latest.when}, {latest.characters} character(s)"
                       + (f", battle {latest.battle}" if latest.battle else "") + " — type 'continue'.")
    cli.run(banner)
    _offer_save(cli, ctx)
    return 0


def _quote(token: str) -> str:
    return f'"{token}"' if " " in token else token


def run() -> None:
    """Console entry point (`optimaproj`, PyInstaller `optimaproj-cli`)."""
    import sys
    sys.exit(main())


def run_gui() -> None:
    """Window entry point (`optimaproj-gui`, PyInstaller `OptimaProj`):
    the GUI mode by default, other options still apply."""
    import sys
    argv = sys.argv[1:]
    if not any(a in ("--chars", "-c", "--text", "-t", "--gui", "-g") for a in argv):
        argv = ["--gui", *argv]
    sys.exit(main(argv))
