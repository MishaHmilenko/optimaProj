"""Turn order and turn history.

Timeline (initiative by speed, design doc 5.4)
    interval(c) = turn_length * base_speed / speed(c)
    first action of c at  interval(c) / 2,  then every interval(c)
    turn n contains every action with time in (turn_length*(n-1), turn_length*n]
    ties: higher speed first, then heroes before enemies, then list order

With turn_length = base_speed = 100:
    speed 100 -> acts at 50                (1 action per turn)
    speed 150 -> acts at 33, 100 | 167     (1.5 per turn on average, before the 100s)
    speed 200 -> acts at 25, 75            (2 per turn: first of all, then mid-turn)
Speed buffs/debuffs change the interval from the next action on.

Turn / ActionRecord
    Every resolved action (and every effect tick) becomes an ActionRecord
    inside the current Turn, so the battle history can be shown and saved.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Sequence

from infra.rendering import IRenderable, IRenderer

from .config import GameConfig

if TYPE_CHECKING:
    from .character import Character


@dataclass
class ActionRecord:
    turn: int
    time: float
    actor: str
    side: str            # "hero" | "enemy"
    action: str          # attack, skill, heal, defend, effect (DoT), regen (HoT), stun, flee
    target: str = ""
    target_side: str = ""
    amount: int = 0      # damage for attack/skill/effect, healing for heal/regen
    detail: str = ""     # e.g. damage breakdown "30 physical -8 armor = 22"
    text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Turn(IRenderable):
    number: int
    records: list[ActionRecord] = field(default_factory=list)

    def add(self, record: ActionRecord) -> None:
        self.records.append(record)

    def render(self, renderer: IRenderer) -> None:
        renderer.title(f"Turn {self.number}")
        renderer.table(
            ["Time", "Actor", "Action", "Target", "Amount", "Details"],
            [[f"{r.time:g}", r.actor, r.action, r.target, r.amount or "", r.detail] for r in self.records],
        )

    def to_dict(self) -> dict:
        return {"number": self.number, "records": [r.to_dict() for r in self.records]}

    @classmethod
    def from_dict(cls, data: dict) -> "Turn":
        return cls(data["number"], [ActionRecord(**r) for r in data.get("records", [])])


class Timeline:
    def __init__(self, config: GameConfig, participants: Sequence["Character"],
                 heroes: Sequence["Character"]) -> None:
        self._config = config
        self._participants = list(participants)
        self._hero_ids = {id(h) for h in heroes}
        self._next_at = [self.interval(c) / 2 for c in self._participants]

    def interval(self, character: "Character") -> float:
        return self._config.turn_length * self._config.base_speed / character.speed

    def turn_of(self, time: float) -> int:
        length = self._config.turn_length
        return max(1, -int(-time // length))  # ceil

    def _key(self, index: int) -> tuple:
        character = self._participants[index]
        is_enemy = id(character) not in self._hero_ids
        return (round(self._next_at[index], 6), -character.speed, is_enemy, index)

    def peek(self) -> tuple["Character", float] | None:
        alive = [i for i, c in enumerate(self._participants) if c.is_alive]
        if not alive:
            return None
        index = min(alive, key=self._key)
        return self._participants[index], round(self._next_at[index], 2)

    def advance(self, character: "Character") -> None:
        index = self._participants.index(character)
        self._next_at[index] += self.interval(character)

    def upcoming(self, count: int) -> list[tuple["Character", float]]:
        """Preview of the next actions (does not change the timeline)."""
        saved = list(self._next_at)
        result = []
        try:
            for _ in range(count):
                nxt = self.peek()
                if nxt is None:
                    break
                result.append(nxt)
                self.advance(nxt[0])
        finally:
            self._next_at = saved
        return result

    # -- persistence ---------------------------------------------------------------

    def state(self) -> list[float]:
        return list(self._next_at)

    def restore(self, next_at: list[float]) -> None:
        if len(next_at) != len(self._participants):
            raise ValueError("Saved timeline does not match the participants")
        self._next_at = list(next_at)
