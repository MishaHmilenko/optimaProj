"""SaveRepository - save slots of the text game.

One save = one JSON file in the saves folder (`<saves>/<slot>.json`)
with everything needed to continue playing:

    {
      "format": "optimaproj-save", "version": 3,
      "meta":    {slot, kind: manual|auto, saved_at, characters, battle},
      "catalog": user's characters (custom and from the API), items, abilities,
      "battle":  unfinished battle (BattleRepository payload) or null
    }

* writes are atomic and keep the previous version as `<slot>.json.bak`;
  a damaged file is read from that backup instead;
* `latest()` is "the last save" - manual or autosave, whichever is newer;
* older formats still load: the practical-12/13 catalog file (no
  version, with a text document) and a bare battle file (version 2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from infra import CorruptFileError, backup_path, read_json, write_json

from . import game_serializer
from .battle_repository import FORMAT_VERSION as BATTLE_VERSION
from .battle_repository import BattleRepository

SAVE_FORMAT = "optimaproj-save"
SAVE_VERSION = 3
AUTOSAVE_SLOT = "autosave"
SLOT_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


@dataclass(frozen=True)
class SaveInfo:
    slot: str
    path: Path
    kind: str
    saved_at: str
    characters: int
    battle: str | None

    @property
    def when(self) -> str:
        return self.saved_at.replace("T", " ")[:19]


@dataclass
class LoadedGame:
    characters: list[tuple[str, Any]]
    items: list[tuple[str, Any]]
    abilities: list[tuple[str, Any]]
    battle: dict | None
    info: SaveInfo
    from_backup: bool = False


class SaveRepository:
    def __init__(self, root: str | Path, clock: Callable[[], datetime] = datetime.now) -> None:
        self._root = Path(root)
        self._clock = clock
        self._battles = BattleRepository()

    @property
    def root(self) -> Path:
        return self._root

    @property
    def battles(self) -> BattleRepository:
        return self._battles

    def resolve(self, target: str) -> Path:
        """A slot name ('main', 'boss-fight') or a path to a .json file."""
        if SLOT_RE.match(target):
            return self._root / f"{target}.json"
        if target.endswith(".json") or "/" in target or "\\" in target:
            return Path(target).expanduser()
        raise ValueError(f"Bad slot name '{target}': use letters, digits, '-' and '_' (or a path to .json).")

    def exists(self, target: str) -> bool:
        return self.resolve(target).is_file()

    # -- write -------------------------------------------------------------------------

    def build(self, *, characters, items, abilities, battle=None, slot: str = "", kind: str = "manual") -> dict:
        battle_payload = self._battles.to_dict(battle) if battle is not None and not battle.is_over else None
        return {
            "format": SAVE_FORMAT,
            "version": SAVE_VERSION,
            "meta": {
                "slot": slot,
                "kind": kind,
                "saved_at": self._clock().isoformat(timespec="microseconds"),
                "characters": len(characters),
                "battle": self._battles.summary(battle_payload) if battle_payload else None,
            },
            "catalog": game_serializer.catalog_to_dict(characters, items, abilities),
            "battle": battle_payload,
        }

    def save(self, target: str, *, characters, items, abilities, battle=None, kind: str = "manual") -> SaveInfo:
        path = self.resolve(target)
        payload = self.build(characters=characters, items=items, abilities=abilities, battle=battle,
                             slot=path.stem, kind=kind)
        self.write(path, payload)
        return self._info(path, payload)

    def write(self, path: Path, payload: dict) -> None:
        write_json(path, payload, backup=True)

    # -- read --------------------------------------------------------------------------

    def load(self, target: str) -> LoadedGame:
        path = self.resolve(target)
        if not path.is_file() and not backup_path(path).is_file():
            raise FileNotFoundError(f"No such save: {target}")
        payload, from_backup = read_json(path)
        if not isinstance(payload, dict):
            raise CorruptFileError(f"{path}: not a save file")
        payload = self._upgrade(payload, path)
        characters, items, abilities = game_serializer.catalog_from_dict(payload.get("catalog", {}))
        return LoadedGame(characters, items, abilities, payload.get("battle"), self._info(path, payload),
                          from_backup)

    def _upgrade(self, payload: dict, path: Path) -> dict:
        """Migrates older files to the current layout (in memory)."""
        if payload.get("format") == SAVE_FORMAT:
            if payload.get("version") != SAVE_VERSION:
                raise ValueError(f"{path}: save version {payload.get('version')} is not supported")
            return payload
        if "timeline" in payload and payload.get("version") == BATTLE_VERSION:   # bare battle file
            meta = {"slot": path.stem, "kind": "legacy", "saved_at": self._mtime(path), "characters": 0,
                    "battle": self._battles.summary(payload)}
            return {"meta": meta, "catalog": {}, "battle": payload}
        if "catalog" in payload and "version" not in payload:                     # practical 12/13 catalog
            count = len(payload["catalog"].get("characters", []))
            meta = {"slot": path.stem, "kind": "legacy", "saved_at": self._mtime(path), "characters": count,
                    "battle": None}
            return {"meta": meta, "catalog": payload["catalog"], "battle": None}
        raise ValueError(f"{path}: unknown save format")

    @staticmethod
    def _mtime(path: Path) -> str:
        source = path if path.is_file() else backup_path(path)
        return datetime.fromtimestamp(source.stat().st_mtime).isoformat(timespec="microseconds")

    @staticmethod
    def _info(path: Path, payload: dict) -> SaveInfo:
        meta = payload.get("meta", {})
        return SaveInfo(meta.get("slot") or path.stem, path, meta.get("kind", "manual"),
                        meta.get("saved_at", ""), int(meta.get("characters", 0)), meta.get("battle"))

    def list(self) -> list[SaveInfo]:
        """Save slots in the saves folder, newest first (other JSON files
        such as results.json are not saves and are skipped)."""
        if not self._root.is_dir():
            return []
        infos = []
        for path in self._root.glob("*.json"):
            try:
                payload, _ = read_json(path)
            except (OSError, ValueError):
                continue
            if isinstance(payload, dict) and payload.get("format") == SAVE_FORMAT:
                infos.append(self._info(path, payload))
        return sorted(infos, key=lambda info: info.saved_at, reverse=True)

    def latest(self, *, with_battle: bool = False) -> SaveInfo | None:
        return next((i for i in self.list() if i.battle or not with_battle), None)

    def delete(self, slot: str) -> bool:
        path = self.resolve(slot)
        found = path.is_file()
        path.unlink(missing_ok=True)
        backup_path(path).unlink(missing_ok=True)
        return found
