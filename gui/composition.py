"""Composition root of the GUI (no Qt here): the same characters context
as the console version, but with GuiConsole as its console."""

from __future__ import annotations

import random

from cli.app import build_characters_cli, build_genshin_service
from infra import AppPaths

from .viewmodels import CatalogViewModel, GameViewModel, GuiConsole


def build_view_models(*, offline: bool = False, home: str | None = None, seed: int | None = None,
                      config_path: str | None = None, saves: str | None = None, autosave: bool = True,
                      service=None):
    console = GuiConsole()
    paths = AppPaths.under(home) if home else AppPaths.default()
    rng = random.Random(seed) if seed is not None else None
    cli, ctx = build_characters_cli(console, offline=offline, service=service, save_dir=saves, rng=rng,
                                    config_path=config_path, paths=paths, autosave=autosave)
    game = GameViewModel(cli, ctx, console)
    offline_factory = None if service is not None else (lambda: build_genshin_service(True, rng, paths)[0])
    catalog = CatalogViewModel(ctx, run_command=game.execute, offline_factory=offline_factory, offline=offline)
    game.catalog_changed.subscribe(lambda: catalog.reload_mine() if catalog.source == "mine" else None)
    return catalog, game
