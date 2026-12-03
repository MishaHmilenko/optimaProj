"""GameConfig — every tunable number of the game rules in one place.

The rules (combat.py, battle.py, effects.py) read their constants from
a GameConfig instead of hard-coding them, so balance can be changed in
a JSON file (loaded by the persistence layer, data/config_repository.py)
without touching code. The defaults below are the reference values the
design document describes.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields


@dataclass(frozen=True)
class GameConfig:
    # -- turn order ------------------------------------------------------------
    turn_length: int = 100          # time units in one turn (round)
    base_speed: int = 100           # speed that gives exactly one action per turn

    # -- damage ----------------------------------------------------------------
    max_resist: float = 0.9         # resist can never block more than 90%
    magic_resist_factor: float = 1.5  # resists work 1.5x better against magic
    defend_multiplier: float = 0.5  # damage taken while defending
    min_damage: int = 0             # damage after armor below this -> fully blocked

    # -- healing ---------------------------------------------------------------
    heal_ratio: float = 0.5         # basic heal = attack * heal_ratio ...
    min_heal: int = 10              # ... but at least this much

    # -- abilities ---------------------------------------------------------------
    talent_multipliers: dict[str, float] = field(default_factory=lambda: {
        "NORMAL_ATTACK": 1.0, "ELEMENTAL_SKILL": 1.5, "ELEMENTAL_BURST": 2.5})
    talent_cooldowns: dict[str, int] = field(default_factory=lambda: {
        "NORMAL_ATTACK": 0, "ELEMENTAL_SKILL": 2, "ELEMENTAL_BURST": 4})

    # -- enemies -----------------------------------------------------------------
    ai_ability_chance: float = 0.35

    def __post_init__(self) -> None:
        if self.turn_length <= 0 or self.base_speed <= 0:
            raise ValueError("turn_length and base_speed must be positive")
        if not 0 <= self.max_resist < 1:
            raise ValueError("max_resist must be in [0, 1)")
        if not 0 <= self.defend_multiplier <= 1:
            raise ValueError("defend_multiplier must be in [0, 1]")

    @classmethod
    def from_dict(cls, raw: dict) -> "GameConfig":
        known = {f.name for f in fields(cls)}
        unknown = set(raw) - known
        if unknown:
            raise ValueError(f"Unknown game config keys: {', '.join(sorted(unknown))}")
        return cls(**raw)

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}


DEFAULT_CONFIG = GameConfig()
