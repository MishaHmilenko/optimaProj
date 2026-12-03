"""Generates combat stats for imported characters.

The genshin.dev database has no base stats, so - as the practical
allows - they are rolled randomly from a range that depends on rarity.
The random source is injected, which keeps the generator deterministic
in tests (random.Random(seed)) and random in the real application.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Stats:
    health: int
    armor: int
    attack_power: int
    resist: float = 0.0
    speed: int = 100
    crit_chance: float = 0.0


class StatGenerator:
    # rarity -> (minimum stats, maximum stats), both inclusive
    RANGES: dict[int, tuple[Stats, Stats]] = {
        3: (Stats(70, 3, 8), Stats(95, 7, 12)),
        4: (Stats(90, 5, 12), Stats(115, 10, 17)),
        5: (Stats(110, 8, 16), Stats(140, 14, 22)),
    }

    # rarity -> (min resist, max resist) and crit chance
    RESIST: dict[int, tuple[float, float]] = {3: (0.0, 0.05), 4: (0.05, 0.15), 5: (0.1, 0.2)}
    CRIT: dict[int, float] = {3: 0.05, 4: 0.05, 5: 0.1}
    SPEED = (90, 115)

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()

    def generate(self, rarity: int) -> Stats:
        clamped = min(max(rarity, min(self.RANGES)), max(self.RANGES))
        low, high = self.RANGES[clamped]
        # the first three rolls are unchanged since practical 8, so old seeds give old stats
        health = self._rng.randint(low.health, high.health)
        armor = self._rng.randint(low.armor, high.armor)
        attack = self._rng.randint(low.attack_power, high.attack_power)
        res_low, res_high = self.RESIST[clamped]
        return Stats(
            health=health,
            armor=armor,
            attack_power=attack,
            resist=round(self._rng.uniform(res_low, res_high), 2),
            speed=self._rng.randint(*self.SPEED),
            crit_chance=self.CRIT[clamped],
        )
