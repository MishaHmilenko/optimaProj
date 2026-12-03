"""Persistence for the text game:

* BattleRepository  - full state of an unfinished battle (to continue later)
* ResultsRepository - history of finished battles (results table)
* ConfigRepository  - GameConfig from a JSON file (game balance)
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict
from pathlib import Path

from core.game import Battle, BattleResult, EnemyAI, Game, GameConfig, Turn
from infra import read_json, write_json

from . import game_serializer

FORMAT_VERSION = 2


class BattleRepository:
    """Saves / loads a battle in progress: rules (config), fighters with
    their effects and cooldowns, the speed timeline, whose action is
    pending and the whole turn history."""

    def to_dict(self, battle: Battle) -> dict:
        heroes = [(f"h{i}", c) for i, c in enumerate(battle.heroes, start=1)]
        enemies = [(f"e{i}", c) for i, c in enumerate(battle.enemies, start=1)]
        pending = battle.current_hero
        payload = {
            "version": FORMAT_VERSION,
            "config": battle.config.to_dict(),
            "timeline": battle.timeline.state(),
            "pending": battle.participants.index(pending) if pending is not None else None,
            "pending_time": battle.pending_time,
            "history": [turn.to_dict() for turn in battle.history],
            "catalog": game_serializer.catalog_to_dict(heroes + enemies, [], []),
        }
        return payload

    def from_dict(self, payload: dict, game: Game, ai: EnemyAI | None = None,
                  rng: random.Random | None = None, source: str = "battle") -> Battle:
        if payload.get("version") != FORMAT_VERSION:
            raise ValueError(f"{source}: unsupported battle save format (version {payload.get('version')})")
        characters, _, _ = game_serializer.catalog_from_dict(payload["catalog"])
        heroes = [c for key, c in characters if key.startswith("h")]
        enemies = [c for key, c in characters if key.startswith("e")]
        battle = Battle(game, heroes, enemies, ai, config=GameConfig.from_dict(payload["config"]),
                        rng=rng, clone=False)
        battle.restore(
            timeline=payload["timeline"],
            history=[Turn.from_dict(t) for t in payload.get("history", [])],
            pending=payload.get("pending"),
            pending_time=payload.get("pending_time"),
        )
        return battle

    @staticmethod
    def summary(payload: dict) -> str:
        """'turn 3: Hero vs Orc' without building the battle."""
        characters, _, _ = game_serializer.catalog_from_dict(payload.get("catalog", {}))
        side = lambda prefix: ", ".join(c.name for key, c in characters if key.startswith(prefix))
        turns = payload.get("history", [])
        turn = turns[-1].get("number", len(turns)) if turns else 1
        return f"turn {turn}: {side('h')} vs {side('e')}"

    def save(self, path: str, battle: Battle) -> None:
        write_json(path, self.to_dict(battle), backup=True)

    def load(self, path: str, game: Game, ai: EnemyAI | None = None,
             rng: random.Random | None = None) -> Battle:
        payload, _ = read_json(path)
        return self.from_dict(payload, game, ai, rng, source=path)


class ResultsRepository:
    """Append-only JSON list of finished battles."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> str:
        return str(self._path)

    def all(self) -> list[BattleResult]:
        if not self._path.is_file():
            return []
        raw, _ = read_json(self._path)
        return [BattleResult(**entry) for entry in raw]

    def append(self, result: BattleResult) -> None:
        results = self.all() + [result]
        write_json(self._path, [asdict(r) for r in results], backup=True)


class ConfigRepository:
    """GameConfig <-> JSON. Missing keys keep their defaults, unknown
    keys are an error (a typo must not be silently ignored)."""

    def load(self, path: str) -> GameConfig:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"{path}: game config must be a JSON object")
        return GameConfig.from_dict(raw)

    def save(self, path: str, config: GameConfig) -> None:
        write_json(path, config.to_dict())
