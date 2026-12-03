"""Renders screenshots of the GUI for the design document (offscreen,
offline samples, scripted game):

    QT_QPA_PLATFORM=offscreen python3 -m gui.qt.screenshots docs/gui
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from gui.composition import build_view_models

from .app import MainWindow


def main(out: str = "docs/gui") -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    target = Path(out)
    target.mkdir(parents=True, exist_ok=True)
    home = tempfile.mkdtemp(prefix="optima-gui-")
    catalog, game = build_view_models(offline=True, home=home, seed=5)
    window = MainWindow(catalog, game, offline=True)
    window.resize(1180, 760)
    catalog.load_database()
    window.catalog.select(catalog.visible[0])
    app.processEvents()
    window.grab().save(str(target / "catalog.png"))

    window.tabs.setCurrentWidget(window.game)
    answers = iter([])
    game.console.ask = lambda prompt: next(answers, None)
    for command in ("import samples/profiles/heroes.json", "db create diluc", "save main",
                    "game start --team c1,c5 --enemies c4", "attack", "attack", "skill 1"):
        game.execute(command)
    game.save("boss-fight")
    app.processEvents()
    window.grab().save(str(target / "game.png"))
    catalog.set_source("mine")
    window.catalog.source.setCurrentIndex(1)
    window.tabs.setCurrentWidget(window.catalog)
    app.processEvents()
    window.grab().save(str(target / "my_characters.png"))
    print(f"saved to {target}")


if __name__ == "__main__":
    main(*sys.argv[1:])
