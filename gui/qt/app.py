"""Main window and entry point of the PyQt6 GUI."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget

from gui.composition import build_view_models
from infra import __version__

from .catalog_view import CatalogView
from .game_view import GameView


class MainWindow(QMainWindow):
    def __init__(self, catalog_vm, game_vm, offline: bool) -> None:
        super().__init__()
        self._title(offline)
        catalog_vm.offline_changed.subscribe(self._title)
        self.resize(1180, 760)
        self.catalog = CatalogView(catalog_vm)
        self.game = GameView(game_vm)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.catalog, "Каталог")
        self.tabs.addTab(self.game, "Гра")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.setCentralWidget(self.tabs)
        self.statusBar().showMessage(f"Дані: {game_vm.ctx.saves.root}")
        game_vm.welcome()

    def _title(self, offline: bool) -> None:
        source = "офлайн-зразки" if offline else "genshin.jmp.blue"
        self.setWindowTitle(f"OptimaProj {__version__} — каталог персонажів і текстова гра ({source})")

    def _tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.game:
            self.game.input.setFocus()
        elif self.catalog.vm.source == "mine":
            self.catalog.vm.reload_mine()


def _self_test(app, window, target: str) -> None:
    """--self-test FILE: once the catalog is loaded, save a picture of the
    window and quit (exit code 0 only if cards were shown). Used to check
    release builds on every OS without a person looking at them."""
    from PyQt6.QtCore import QTimer

    def finish() -> None:
        if window.catalog.vm.busy:
            QTimer.singleShot(200, finish)
            return
        app.processEvents()
        window.grab().save(target)
        cards = len(window.catalog._cards)
        print(f"self-test: {cards} card(s), screenshot {target}", flush=True)
        app.exit(0 if cards else 2)

    QTimer.singleShot(500, finish)
    QTimer.singleShot(60_000, lambda: app.exit(3))  # never hang a CI job


def run_gui(*, offline: bool = False, home: str | None = None, seed: int | None = None,
            config_path: str | None = None, saves: str | None = None, autosave: bool = True,
            resume: bool = False, self_test: str | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("OptimaProj")
    catalog_vm, game_vm = build_view_models(offline=offline, home=home, seed=seed, config_path=config_path,
                                            saves=saves, autosave=autosave)
    window = MainWindow(catalog_vm, game_vm, offline)
    window.show()
    window.catalog.load()
    if resume:
        window.tabs.setCurrentWidget(window.game)
        game_vm.continue_game()
    if self_test:
        _self_test(app, window, self_test)
    return app.exec()
