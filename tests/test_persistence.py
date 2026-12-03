"""Practical 15 - persistence: app folders, safe writes, portrait cache,
API response cache, save slots, autosave and 'continue'."""

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from core.game import Battle, Character, CharacterData, Game
from data import AUTOSAVE_SLOT, Repository, SaveRepository
from infra import (AppPaths, CachingHttpClient, CorruptFileError, FileHttpClient, IHttpClient, ImageCache,
                   RemoteServiceError, backup_path, read_json, sniff_image, write_json)

from .conftest import CliHarness
from .doubles import FakeDisplayer

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
URL = "https://genshin.jmp.blue/characters/albedo/icon-big"


class FakeBytes(IHttpClient):
    """Counts requests; serves PNG bytes (or whatever `body` is)."""

    def __init__(self, body: bytes = PNG) -> None:
        self.body = body
        self.requests = 0
        self.fail = False

    def get_json(self, url):
        self.requests += 1
        if self.fail:
            raise RemoteServiceError("HTTP 521")
        return {"url": url, "n": self.requests}

    def get_bytes(self, url):
        self.requests += 1
        if self.fail:
            raise RemoteServiceError("HTTP 521")
        return self.body


class Clock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


# -- app folders ------------------------------------------------------------------------


@pytest.mark.parametrize("platform, env, expected_data, expected_cache", [
    ("win32", {"LOCALAPPDATA": "C:/Users/u/AppData/Local"},
     "C:/Users/u/AppData/Local/OptimaProj", "C:/Users/u/AppData/Local/OptimaProj/Cache"),
    ("darwin", {}, "/home/u/Library/Application Support/OptimaProj", "/home/u/Library/Caches/OptimaProj"),
    ("linux", {}, "/home/u/.local/share/optimaproj", "/home/u/.cache/optimaproj"),
    ("linux", {"XDG_DATA_HOME": "/x/data", "XDG_CACHE_HOME": "/x/cache"}, "/x/data/optimaproj",
     "/x/cache/optimaproj"),
    ("linux", {"OPTIMA_HOME": "/portable"}, "/portable/data", "/portable/cache"),
])
def test_app_paths_follow_os_conventions(platform, env, expected_data, expected_cache):
    paths = AppPaths.default(env=env, platform=platform, user_home=Path("/home/u"))

    assert paths.data == Path(expected_data)
    assert paths.cache == Path(expected_cache)
    assert paths.saves == paths.data / "saves" and paths.images == paths.cache / "images"


# -- safe writes ------------------------------------------------------------------------


def test_write_keeps_backup_and_read_falls_back_to_it(tmp_path):
    path = tmp_path / "s.json"
    write_json(path, {"v": 1}, backup=True)
    write_json(path, {"v": 2}, backup=True)

    assert json.loads(backup_path(path).read_text()) == {"v": 1}
    path.write_text("{broken")
    assert read_json(path) == ({"v": 1}, True)


def test_read_json_without_usable_backup_is_an_error(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("{broken")

    with pytest.raises(CorruptFileError):
        read_json(path)


def test_atomic_write_leaves_no_temp_files(tmp_path):
    write_json(tmp_path / "a.json", [1, 2])

    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


# -- image cache ------------------------------------------------------------------------


def test_image_is_downloaded_once_then_served_from_disk(tmp_path):
    http = FakeBytes()
    cache = ImageCache(http, tmp_path)

    first = cache.get(URL)
    second = cache.get(URL)

    assert http.requests == 1
    assert not first.from_cache and second.from_cache
    assert first.path == tmp_path / "characters" / "albedo" / "icon-big.png"
    assert first.path.read_bytes() == PNG
    assert (cache.hits, cache.misses) == (1, 1)


def test_cache_survives_restart(tmp_path):
    ImageCache(FakeBytes(), tmp_path).get(URL)
    http = FakeBytes()

    image = ImageCache(http, tmp_path).get(URL)  # a new program run

    assert image.from_cache and http.requests == 0


def test_missing_or_damaged_file_is_downloaded_again(tmp_path):
    http = FakeBytes()
    cache = ImageCache(http, tmp_path)
    path = cache.get(URL).path

    path.write_bytes(b"\x89PNG half")
    cache.get(URL)
    path.unlink()
    cache.get(URL)

    assert http.requests == 3 and path.read_bytes() == PNG


def test_expired_image_is_refreshed(tmp_path):
    http, clock = FakeBytes(), Clock()
    cache = ImageCache(http, tmp_path, max_age=60, clock=clock)
    cache.get(URL)

    clock.now += 61
    cache.get(URL)

    assert http.requests == 2


def test_non_image_response_is_not_cached(tmp_path):
    cache = ImageCache(FakeBytes(b"<html>521</html>"), tmp_path)

    with pytest.raises(RemoteServiceError, match="not an image"):
        cache.get(URL)
    assert cache.lookup(URL) is None and cache.stats().files == 0


@pytest.mark.parametrize("data, ext", [
    (PNG, "png"), (b"\xff\xd8\xff\xe0", "jpg"), (b"GIF89a....", "gif"), (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "webp"),
])
def test_image_type_comes_from_bytes(data, ext):
    assert sniff_image(data)[0] == ext


def test_cache_paths_cannot_escape_the_folder(tmp_path):
    cache = ImageCache(FakeBytes(), tmp_path)

    relative = cache.relative_path("https://x/characters/../../etc/pa ss?wd", "png")

    assert ".." not in relative.parts and relative == Path("characters", "etc", "pa_ss.png")


def test_prune_removes_least_recently_used(tmp_path):
    clock = Clock()
    cache = ImageCache(FakeBytes(), tmp_path, clock=clock)
    old, new = URL, URL.replace("albedo", "diluc")
    cache.get(old)
    clock.now += 10
    cache.get(new)

    removed = cache.prune(max_bytes=len(PNG))

    assert removed == 1 and cache.lookup(old) is None and cache.lookup(new) is not None


def test_clear_removes_files(tmp_path):
    cache = ImageCache(FakeBytes(), tmp_path)
    path = cache.get(URL).path

    assert cache.clear() == 1
    assert not path.exists() and cache.stats().files == 0


# -- API response cache -----------------------------------------------------------------


def test_api_cache_serves_fresh_responses_from_disk(tmp_path):
    http, clock = FakeBytes(), Clock()
    api = CachingHttpClient(http, tmp_path, ttl=100, clock=clock)

    api.get_json("u")
    assert api.get_json("u") == {"url": "u", "n": 1}
    clock.now += 101
    assert api.get_json("u")["n"] == 2
    assert http.requests == 2 and (api.hits, api.misses) == (1, 2)


def test_api_cache_serves_stale_copy_when_service_is_down(tmp_path):
    http, clock = FakeBytes(), Clock()
    api = CachingHttpClient(http, tmp_path, ttl=1, clock=clock)
    api.get_json("u")
    clock.now += 10
    http.fail = True

    assert api.get_json("u") == {"url": "u", "n": 1}
    assert api.stale == 1
    with pytest.raises(RemoteServiceError):
        api.get_json("never-seen")


# -- save slots -------------------------------------------------------------------------


def hero(name="Hero", hp=100, attack=20):
    return Character(CharacterData(name, hp, hp, 0, attack))


class Ticker:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 12, 0)

    def __call__(self):
        self.now += timedelta(minutes=1)
        return self.now


@pytest.fixture
def saves(tmp_path):
    return SaveRepository(tmp_path / "saves", clock=Ticker())


def test_save_and_load_custom_characters(saves):
    custom = hero("Ragnar")
    custom.take_damage(30)

    info = saves.save("main", characters=[("c1", custom)], items=[], abilities=[])
    loaded = saves.load("main")

    assert info.path.name == "main.json" and info.characters == 1
    assert loaded.characters[0][0] == "c1"
    assert loaded.characters[0][1].health == 70 and loaded.battle is None


def test_save_contains_unfinished_battle(saves):
    battle = Battle(Game(FakeDisplayer()), [hero()], [hero("Orc", hp=200, attack=5)], rng=random.Random(1))
    battle.start()
    battle.attack(battle.enemies[0])

    saves.save("fight", characters=[], items=[], abilities=[], battle=battle)
    loaded = saves.load("fight")
    restored = saves.battles.from_dict(loaded.battle, Game(FakeDisplayer()))

    assert loaded.info.battle.endswith("Hero vs Orc")
    assert restored.enemies[0].health == battle.enemies[0].health
    assert len(restored.history) == len(battle.history)


def test_finished_battle_is_not_saved(saves):
    battle = Battle(Game(FakeDisplayer()), [hero()], [hero("Orc")])
    battle.flee()

    assert saves.save("x", characters=[], items=[], abilities=[], battle=battle).battle is None


def test_list_newest_first_and_latest(saves, tmp_path):
    saves.save("a", characters=[], items=[], abilities=[])
    saves.save(AUTOSAVE_SLOT, characters=[], items=[], abilities=[], kind="auto")
    (tmp_path / "saves" / "results.json").write_text("[]")  # not a save

    infos = saves.list()

    assert [i.slot for i in infos] == [AUTOSAVE_SLOT, "a"]
    assert saves.latest().slot == AUTOSAVE_SLOT and saves.latest(with_battle=True) is None


def test_damaged_save_is_restored_from_backup(saves):
    saves.save("main", characters=[("c1", hero("Old"))], items=[], abilities=[])
    saves.save("main", characters=[("c1", hero("New"))], items=[], abilities=[])
    saves.resolve("main").write_text("{ half written")

    loaded = saves.load("main")

    assert loaded.from_backup and loaded.characters[0][1].name == "Old"


def test_bad_slot_name_and_delete(saves):
    with pytest.raises(ValueError, match="slot name"):
        saves.resolve("bad name!")
    saves.save("tmp", characters=[], items=[], abilities=[])

    assert saves.delete("tmp") and not saves.exists("tmp") and not saves.delete("tmp")


def test_old_catalog_file_still_loads(saves, tmp_path):
    from core.text import TextFactory
    path = tmp_path / "catalog.json"
    Repository().save(str(path), characters=[("c1", hero("Legacy"))], items=[], abilities=[],
                      document=TextFactory().create_document())

    loaded = saves.load(str(path))

    assert loaded.info.kind == "legacy" and loaded.characters[0][1].name == "Legacy"


def test_unknown_version_is_rejected(saves):
    saves.save("main", characters=[], items=[], abilities=[])
    path = saves.resolve("main")
    payload = json.loads(path.read_text())
    payload["version"] = 99
    path.write_text(json.dumps(payload))

    with pytest.raises(ValueError, match="version 99"):
        saves.load("main")


# -- CLI: autosave, continue, portraits -------------------------------------------------


def new_run(chars, **kwargs) -> CliHarness:
    """A second program run sharing the save folder and the service."""
    from cli import build_characters_cli
    from cli.framework import BufferConsole

    console = BufferConsole()
    cli, ctx = build_characters_cli(console, service=chars.ctx.service, save_dir=str(chars.ctx.saves.root),
                                    rng=random.Random(7), **kwargs)
    return CliHarness(cli, ctx, console)


def test_autosave_writes_only_when_state_changes(chars):
    autosave = chars.ctx.saves.resolve(AUTOSAVE_SLOT)
    chars.run("help")
    assert not autosave.exists()

    chars.run("create char", "Hero", "200", "0", "60", "", "", "")
    stamp = autosave.stat().st_mtime_ns
    chars.run("ls")

    assert autosave.stat().st_mtime_ns == stamp
    assert chars.ctx.saves.latest().slot == AUTOSAVE_SLOT


def test_continue_restores_characters_in_a_new_run(chars):
    chars.run("create char", "Hero", "200", "0", "60", "", "", "")
    chars.run("db create albedo")

    second = new_run(chars)
    out = second.run("continue")

    assert "Continuing from 'autosave'" in out
    assert second.catalog.find_character("c1").name == "Hero"
    assert second.catalog.find_character("c2").name == "Albedo"


def test_continue_resumes_the_battle_where_it_stopped(chars):
    chars.run("create char", "Hero", "200", "0", "20", "", "", "")
    chars.run("create char", "Orc", "100", "0", "5", "", "", "")
    chars.run("game start --team c1 --enemies c2")
    chars.run("attack")  # autosaved after the action; the terminal is then "closed"

    second = new_run(chars)
    out = second.run("continue")

    assert second.cli.mode.name == "battle"
    assert "The battle continues" in out and "80/100" in out
    assert len(second.ctx.active_battle.history) == len(chars.ctx.active_battle.history)


def test_continue_without_saves(chars):
    assert "no saves yet" in chars.run("continue")


def test_no_autosave_option(chars):
    second = new_run(chars, autosave=False)
    second.run("create char", "Hero", "200", "0", "60", "", "", "")

    assert not second.ctx.saves.exists(AUTOSAVE_SLOT)


def test_saves_command_lists_and_deletes(chars):
    chars.run("create char", "Hero", "200", "0", "60", "", "", "")
    chars.run("save first")

    out = chars.run("saves")
    assert "first" in out and "autosave" in out
    chars.run("saves --delete first")
    assert not chars.ctx.saves.exists("first")


def test_load_tells_about_unfinished_battle(chars):
    chars.run("create char", "Hero", "200", "0", "20", "", "", "")
    chars.run("create char", "Orc", "100", "0", "5", "", "", "")
    chars.run("game start --team c1 --enemies c2")
    chars.run("save boss")
    chars.run("back")

    out = chars.run("load boss")

    assert "unfinished battle" in out and chars.cli.mode.name == "main"
    assert "battle continues" in chars.run("game resume boss")


def test_db_images_download_once(chars):
    first = chars.run("db images albedo diluc")
    second = chars.run("db images albedo")

    assert "2 downloaded" in first and "icon-big.png" in first
    assert "0 downloaded, 1 already in cache" in second
    assert (chars.ctx.service.images.root / "characters" / "diluc" / "icon-big.png").is_file()


def test_db_images_reports_missing_pictures(chars):
    out = chars.run("db images --all --kind all")

    # samples have icon-big and card for 4 characters, no gacha-splash
    assert "8 downloaded" in out and "4 failed" in out


def test_cards_show_local_portrait(chars):
    out = chars.run("db card bennett").replace("\\", "/")
    assert "Portrait" in out and "bennett/icon-big.png" in out

    chars.run("db create bennett")
    assert "bennett/icon-big.png" in chars.run("card c1").replace("\\", "/")


def test_db_cache_stats_and_clear(chars):
    chars.run("db images albedo")
    chars.run("db images albedo")

    out = chars.run("db cache")
    assert "Portraits" in out and "1 / 1" in out
    assert "1 portrait(s)" in chars.run("db cache --clear")


def test_main_with_home_folder(tmp_path):
    from cli.app import main
    from cli.framework import BufferConsole

    home = tmp_path / "home"
    code = main(["--chars", "--offline", "--home", str(home), "db", "create", "diluc"], BufferConsole())
    console = BufferConsole()
    main(["--chars", "--offline", "--home", str(home), "--continue", "ls"], console)

    assert code == 0
    assert (home / "data" / "saves" / "autosave.json").is_file()
    assert "Diluc" in "\n".join(console.lines)
