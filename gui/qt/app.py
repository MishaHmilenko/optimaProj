"""Main window and entry point of the PyQt6 GUI."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget

from gui.composition import build_view_models

from .catalog_view import CatalogView
from .game_view import GameView


class MainWindow(QMainWindow):
    def __init__(self, catalog_vm, game_vm, offline: bool) -> None:
        super().__init__()
        source = "офлайн-зразки" if offline else "genshin.jmp.blue"
        self.setWindowTitle(f"Каталог персонажів і текстова гра — {source}")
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

    def _tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.game:
            self.game.input.setFocus()
        elif self.catalog.vm.source == "mine":
            self.catalog.vm.reload_mine()


def run_gui(*, offline: bool = False, home: str | None = None, seed: int | None = None,
            config_path: str | None = None, saves: str | None = None, autosave: bool = True,
            resume: bool = False) -> int:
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
    return app.exec()
