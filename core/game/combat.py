"""Damage math (the formulas from the design document, section 5.2).

    Hit          what the attacker sends: raw amount, damage type,
                 penetration, crit parameters
    CombatRules  turns a Hit + the target's stats into a DamageReport
    DamageReport the full breakdown (raw, crit, armor, resist, defend,
                 final) - kept in the turn history

Physical damage
    raw'    = raw * (1 + crit_damage)            if the hit crits
    armor'  = armor * (1 - armor_pen)
    through = raw' - armor'                      (<= min_damage -> 0, fully blocked)
    res'    = clamp(resist - resist_pen, 0, max_resist)
    final   = floor(through * (1 - res') * defend)

Magical damage ignores armor; resists work better against it:
    res'    = clamp(resist * magic_resist_factor - resist_pen, 0, max_resist)
    final   = floor(raw' * (1 - res') * defend)

True damage ignores armor and resist (used by nothing that a player can
spam; e.g. future "execute" effects).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from enum import Enum

from .config import DEFAULT_CONFIG, GameConfig


class DamageType(str, Enum):
    PHYSICAL = "physical"
    MAGICAL = "magical"
    TRUE = "true"


@dataclass(frozen=True)
class Hit:
    amount: float
    damage_type: DamageType = DamageType.PHYSICAL
    armor_penetration: float = 0.0   # 0..1, share of armor ignored
    resist_penetration: float = 0.0  # absolute, subtracted from resist
    crit_chance: float = 0.0
    crit_damage: float = 0.5
    source: str = ""


@dataclass(frozen=True)
class DamageReport:
    damage_type: DamageType
    raw: int
    crit: bool
    blocked_by_armor: int
    resisted: int
    reduced_by_defend: int
    final: int

    @property
    def fully_blocked(self) -> bool:
        return self.final == 0 and self.raw > 0

    def describe(self) -> str:
        parts = [f"{self.raw} {self.damage_type.value}"]
        if self.crit:
            parts.append("CRIT")
        if self.blocked_by_armor:
            parts.append(f"-{self.blocked_by_armor} armor")
        if self.resisted:
            parts.append(f"-{self.resisted} resist")
        if self.reduced_by_defend:
            parts.append(f"-{self.reduced_by_defend} defend")
        return " ".join(parts) + f" = {self.final}"


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class CombatRules:
    def __init__(self, config: GameConfig = DEFAULT_CONFIG, rng: random.Random | None = None) -> None:
        self.config = config
        self._rng = rng or random.Random()

    def effective_resist(self, resist: float, hit: Hit) -> float:
        cfg = self.config
        if hit.damage_type is DamageType.TRUE:
            return 0.0
        factor = cfg.magic_resist_factor if hit.damage_type is DamageType.MAGICAL else 1.0
        return clamp(resist * factor - hit.resist_penetration, 0.0, cfg.max_resist)

    def resolve(self, hit: Hit, armor: float, resist: float, defending: bool) -> DamageReport:
        cfg = self.config
        crit = hit.crit_chance > 0 and self._rng.random() < hit.crit_chance
        raw = hit.amount * (1 + hit.crit_damage) if crit else hit.amount

        if hit.damage_type is DamageType.PHYSICAL:
            effective_armor = round(armor * (1 - clamp(hit.armor_penetration, 0.0, 1.0)))
            through = raw - effective_armor
            if through <= cfg.min_damage:
                through = 0.0
            blocked = raw - through
        else:
            through, blocked = raw, 0.0

        after_resist = through * (1 - self.effective_resist(resist, hit))
        final = after_resist * cfg.defend_multiplier if defending else after_resist

        raw_i, final_i = round(raw), math.floor(final + 1e-9)
        blocked_i = round(blocked)
        resisted_i = round(through - after_resist)
        defend_i = round(after_resist - final) if defending else 0
        return DamageReport(hit.damage_type, raw_i, crit, blocked_i, resisted_i, defend_i, final_i)

    def heal_amount(self, attack: int) -> int:
        return max(self.config.min_heal, round(attack * self.config.heal_ratio))


DEFAULT_RULES = CombatRules(DEFAULT_CONFIG, random.Random(0))
