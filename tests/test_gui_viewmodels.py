"""Practical 16 - GUI ViewModels (MVVM). No Qt here: the screens'
logic is checked through the ViewModels' state and events."""

import pytest

from gui.composition import build_view_models
from gui.viewmodels import GuiConsole


def answers(*values):
    it = iter(values)
    return lambda prompt: next(it, None)


@pytest.fixture
def vms(genshin_service, tmp_path):
    catalog, game = build_view_models(service=genshin_service, saves=str(tmp_path / "saves"), seed=7)
    lines = []
    game.console.line_written.subscribe(lines.append)
    return catalog, game, lines


def test_database_cards_have_portraits_and_info(vms):
    catalog, _, _ = vms
    shown = []
    catalog.cards_changed.subscribe(shown.append)

    catalog.load_database()

    names = [item.name for item in shown[-1]]
    assert names == ["Albedo", "Bennett", "Diluc", "Xiangling"]
    albedo = shown[-1][0]
    assert albedo.image_path.replace("\\", "/").endswith("characters/albedo/icon-big.png")
    assert albedo.card.element == "Geo" and albedo.card.stars == "★★★★★"
    assert albedo.short_info == "Geo · Sword · Mondstadt"
    assert "з портретом: 4" in catalog.status and not catalog.busy


def test_portraits_are_downloaded_only_once(vms, genshin_service):
    catalog, _, _ = vms
    catalog.load_database()
    images = genshin_service.images

    catalog.load_database()

    assert images.misses == 4 and images.hits == 4


def test_filter_and_sort(vms):
    catalog, _, _ = vms
    catalog.load_database()

    catalog.set_filter("pyro liyue")
    assert [i.name for i in catalog.visible] == ["Xiangling"]
    catalog.set_filter("")
    catalog.set_sort("rarity")
    assert [len(i.card.stars) for i in catalog.visible] == [5, 5, 4, 4]


def test_progress_is_reported(vms):
    catalog, _, _ = vms
    steps = []

    catalog.fetch_database(lambda i, total, slug: steps.append((i, total, slug)))

    assert steps[0] == (1, 4, "albedo") and steps[-1] == (4, 4, "xiangling")


def test_load_failure_becomes_status(vms):
    catalog, _, _ = vms
    catalog.fail(RuntimeError("HTTP 521"))

    assert "HTTP 521" in catalog.status and not catalog.busy


def test_add_to_catalog_goes_through_the_cli(vms):
    catalog, game, lines = vms
    catalog.load_database()

    catalog.add_to_catalog(catalog.visible[2])
    catalog.set_source("mine")

    assert any("Created Diluc" in line for line in lines)
    assert [i.name for i in catalog.visible] == ["Diluc"]
    assert catalog.visible[0].image_path  # portrait of a catalog character is the cached file
    assert game.ctx.saves.exists("autosave")


def test_custom_characters_have_no_picture(vms):
    catalog, game, _ = vms
    game.execute("import samples/profiles/heroes.json")

    catalog.set_source("mine")

    assert len(catalog.visible) == 4
    assert all(item.image_path == "" for item in catalog.visible)
    assert catalog.visible[0].initials


def test_game_console_shows_output_and_mode(vms):
    _, game, lines = vms
    modes = []
    game.mode_changed.subscribe(lambda mode, prompt: modes.append(mode))
    game.execute("create char")  # dialog without an answer callback -> cancelled
    game.console.ask = answers("Hero", "200", "0", "60", "", "", "")
    game.execute("create char")
    game.console.ask = None
    game.execute("game start --team c1 --enemies random")

    assert "Input cancelled." in "\n".join(lines)
    assert modes[-1] == "battle" and game.in_battle
    assert [a.command for a in game.actions][:2] == ["attack", "defend"]


def test_dialog_answers_are_echoed(vms):
    _, game, lines = vms
    game.console.ask = answers("Hero", "200", "0", "60", "", "", "")

    game.execute("create char")

    assert any(line.startswith("Name") and line.endswith("Hero") for line in lines)


def test_save_buttons(vms):
    _, game, lines = vms
    game.console.ask = answers("Hero", "200", "0", "60", "", "", "")
    game.execute("create char")
    saves = []
    game.saves_changed.subscribe(saves.append)

    game.save("slot1")
    game.execute("rm c1 --yes")
    game.load("slot1")

    assert "slot1" in [s.slot for s in saves[0]]
    assert game.ctx.catalog.find_character("c1").name == "Hero"
    assert game.delete("slot1") and not game.delete("slot1")


def test_continue_and_load_are_blocked_in_battle(vms):
    _, game, lines = vms
    game.execute("import samples/profiles/heroes.json")
    game.execute("game start --team c1 --enemies c4")

    assert not game.load("main") and not game.continue_game()
    assert game.save("") and game.ctx.saves.latest(with_battle=True).slot == "main"


def test_exit_does_not_stop_the_window(vms):
    _, game, lines = vms
    game.execute("exit")

    assert "закрийте вікно" in lines[-1]


def test_history_navigation(vms):
    _, game, _ = vms
    for cmd in ("ls", "help", "ls"):
        game.execute(cmd)

    assert game.previous() == "ls" and game.previous() == "help" and game.previous() == "ls"
    assert game.next() == "help" and game.next() == "ls" and game.next() == ""


def test_gui_console_progress_rewrites_one_line():
    console = GuiConsole()
    written, replaced = [], []
    console.line_written.subscribe(written.append)
    console.line_replaced.subscribe(replaced.append)

    console.write_inline("[#   ] 1/4")
    console.write_inline("[##  ] 2/4")
    console.write_inline("[####] 4/4\n")
    console.write("\x1b[1mbold\x1b[0m")

    assert written == ["[#   ] 1/4", "bold"]
    assert replaced == ["[##  ] 2/4", "[####] 4/4"]


def test_welcome_mentions_last_save(vms, tmp_path, genshin_service):
    _, game, _ = vms
    game.execute("import samples/profiles/heroes.json")

    _, second = build_view_models(service=genshin_service, saves=str(tmp_path / "saves"))
    lines = []
    second.console.line_written.subscribe(lines.append)
    second.welcome()

    assert any("Останній сейв: 'autosave'" in line for line in lines)
