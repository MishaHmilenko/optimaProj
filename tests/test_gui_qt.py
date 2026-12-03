"""Smoke tests of the PyQt6 Views (offscreen, skipped without PyQt6)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from gui.composition import build_view_models  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def window(app, genshin_service, tmp_path):
    from gui.qt.app import MainWindow

    catalog, game = build_view_models(service=genshin_service, saves=str(tmp_path / "saves"), seed=3)
    return MainWindow(catalog, game, offline=True)


def test_catalog_shows_a_card_per_character(window, app):
    window.catalog.vm.load_database()
    app.processEvents()

    cards = window.catalog._cards
    assert [c.item.name for c in cards] == ["Albedo", "Bennett", "Diluc", "Xiangling"]
    assert "Albedo" in window.catalog.details.text.text()
    assert not window.catalog.details.picture.pixmap().isNull()


def test_search_field_filters_cards(window, app):
    window.catalog.vm.load_database()
    window.catalog.search.setText("geo")
    app.processEvents()

    assert [c.item.name for c in window.catalog._cards] == ["Albedo"]


def test_game_input_and_buttons(window, app):
    view = window.game
    view.input.setText("import samples/profiles/heroes.json")
    view.submit()
    view.vm.execute("game start --team c1 --enemies c4")
    app.processEvents()

    labels = [view.actions.itemAt(i).widget().text() for i in range(view.actions.count())]
    assert "Атака" in labels and view.prompt.text() == "battle> "
    assert "Imported" in view.output.toPlainText()
    view.saves.slot.setText("gui-slot")
    view.saves.save.click()
    assert any(view.saves.list.item(i).data(256) == "gui-slot" for i in range(view.saves.list.count()))
    assert not view.saves.load.isEnabled()  # loading is blocked during a battle
