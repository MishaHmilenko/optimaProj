"""Practical 17 - packaging: bundled resources, entry points, version,
offline fallback of the window app."""

import sys
import tomllib
from pathlib import Path

import pytest

from infra import __version__, resource
from infra import resources as res

ROOT = Path(__file__).resolve().parent.parent


def test_version_is_the_single_source_for_the_package():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())

    assert meta["tool"]["setuptools"]["dynamic"]["version"]["attr"] == "infra.version.__version__"
    assert __version__.count(".") == 2


def test_entry_points_exist():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    from cli import app

    assert meta["scripts"]["optimaproj"] == "cli.app:run" and callable(app.run)
    assert meta["gui-scripts"]["optimaproj-gui"] == "cli.app:run_gui" and callable(app.run_gui)


def test_every_bundled_file_is_in_the_wheel_data():
    """data-files in pyproject must cover everything under samples/ and config/."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["data-files"]
    listed = {p for patterns in data.values() for pattern in patterns for p in ROOT.glob(pattern)}
    shipped = {p for folder in ("samples", "config") for p in (ROOT / folder).rglob("*") if p.is_file()}

    assert shipped - listed == set()


def test_resource_prefers_the_pyinstaller_bundle(tmp_path, monkeypatch):
    (tmp_path / "samples" / "profiles").mkdir(parents=True)
    (tmp_path / "samples" / "profiles" / "heroes.json").write_text("[]")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    assert resource("samples", "profiles", "heroes.json") == tmp_path / "samples" / "profiles" / "heroes.json"


def test_resource_falls_back_to_the_installed_share_folder(tmp_path, monkeypatch):
    share = tmp_path / "share" / "optimaproj" / "config"
    share.mkdir(parents=True)
    (share / "x.json").write_text("{}")
    monkeypatch.setattr(res, "SOURCE_ROOT", tmp_path / "nowhere")
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    assert resource("config", "x.json") == share / "x.json"


def test_bundled_samples_import_from_any_folder(chars, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert "Imported: Ragnar" in chars.run("import samples/profiles/heroes.json")


def test_version_option(capsys):
    from cli.app import main

    with pytest.raises(SystemExit) as stop:
        main(["--version"])

    assert stop.value.code == 0 and __version__ in capsys.readouterr().out


@pytest.mark.parametrize("argv, expected", [
    ([], ["--gui"]),
    (["--offline"], ["--gui", "--offline"]),
    (["--chars", "ls"], ["--chars", "ls"]),
])
def test_window_entry_point_defaults_to_gui(monkeypatch, argv, expected):
    from cli import app
    seen = []
    monkeypatch.setattr(app, "main", lambda a: seen.append(a) or 0)
    monkeypatch.setattr(sys, "argv", ["OptimaProj", *argv])

    with pytest.raises(SystemExit):
        app.run_gui()

    assert seen == [expected]


def test_window_falls_back_to_offline_samples(genshin_service, tmp_path):
    from gui.viewmodels import CatalogViewModel
    from cli.app import build_characters_cli
    from cli.framework import BufferConsole

    cli, ctx = build_characters_cli(BufferConsole(), service=genshin_service, save_dir=str(tmp_path))
    ctx.service = None  # "online" service that is unavailable
    vm = CatalogViewModel(ctx, offline_factory=lambda: genshin_service)
    offered, switched = [], []
    vm.offline_offered.subscribe(offered.append)
    vm.offline_changed.subscribe(switched.append)

    vm.fail(RuntimeError("HTTP 521"))
    vm.go_offline()
    vm.load_database()

    assert offered and switched == [True] and vm.offline and not vm.can_go_offline
    assert len(vm.visible) == 4
    assert cli.exec_command("db chars") and "albedo" in "\n".join(cli.console.lines)  # CLI follows the switch
