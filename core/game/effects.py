"""Status effects: buffs, debuffs, damage over time, stun.

An effect lives on a character for `duration` of that character's own
actions. At the start of each of the owner's actions the battle calls
on_action_start() (damage/heal over time, stun); after the action the
duration goes down by one and expired effects are removed.

Stat modifiers use one formula for every stat (design doc 5.3):

    effective = max(0, (base + sum(flat)) * (1 + sum(percent)))

Applying an effect with the same name again refreshes its duration
instead of stacking.

ELEMENT EFFECTS: talents of imported characters apply an effect that
depends on the character's vision (element) - see element_effect().
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import TYPE_CHECKING, ClassVar

from .combat import DamageType, Hit

if TYPE_CHECKING:
    from .character import Character

MODIFIABLE_STATS = ("attack_power", "armor", "resist", "speed", "crit_chance")


@dataclass
class StatusEffect:
    kind: ClassVar[str] = "effect"
    name: str
    duration: int
    debuff: bool = False

    def modifiers(self) -> dict[str, tuple[float, float]]:
        """stat -> (flat, percent)."""
        return {}

    @property
    def skips_action(self) -> bool:
        return False

    def on_action_start(self, owner: "Character") -> str | None:
        """Called before the owner acts; returns a log line or None."""
        return None

    def describe(self) -> str:
        return f"{self.name} ({self.duration})"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["kind"] = self.kind
        return {k: (v.value if isinstance(v, DamageType) else v) for k, v in data.items()}


@dataclass
class StatModifier(StatusEffect):
    """Generic buff (positive values) or debuff (negative values)."""

    kind: ClassVar[str] = "modifier"
    stat: str = "attack_power"
    flat: float = 0.0
    percent: float = 0.0

    def __post_init__(self) -> None:
        if self.stat not in MODIFIABLE_STATS:
            raise ValueError(f"Cannot modify stat '{self.stat}'")

    def modifiers(self) -> dict[str, tuple[float, float]]:
        return {self.stat: (self.flat, self.percent)}

    def describe(self) -> str:
        change = f"{self.percent:+.0%}" if self.percent else f"{self.flat:+g}"
        return f"{self.name}: {self.stat} {change} ({self.duration})"


@dataclass
class DamageOverTime(StatusEffect):
    kind: ClassVar[str] = "dot"
    per_action: int = 5
    damage_type: DamageType = DamageType.MAGICAL

    def __post_init__(self) -> None:
        self.damage_type = DamageType(self.damage_type)
        self.debuff = True

    def on_action_start(self, owner: "Character") -> str | None:
        report = owner.take_hit(Hit(self.per_action, self.damage_type, source=self.name))
        return f"{owner.name} suffers {report.final} from {self.name} (HP {owner.health}/{owner.max_health})."

    def describe(self) -> str:
        return f"{self.name}: {self.per_action}/action ({self.duration})"


@dataclass
class HealOverTime(StatusEffect):
    kind: ClassVar[str] = "hot"
    per_action: int = 5

    def on_action_start(self, owner: "Character") -> str | None:
        healed = owner.heal(self.per_action)
        return f"{owner.name} regenerates {healed} HP from {self.name}."


@dataclass
class Stun(StatusEffect):
    kind: ClassVar[str] = "stun"

    def __post_init__(self) -> None:
        self.debuff = True

    @property
    def skips_action(self) -> bool:
        return True

    def on_action_start(self, owner: "Character") -> str | None:
        return f"{owner.name} is {self.name.lower()} and loses the action!"


_REGISTRY: dict[str, type[StatusEffect]] = {
    cls.kind: cls for cls in (StatModifier, DamageOverTime, HealOverTime, Stun)
}


def effect_from_dict(data: dict) -> StatusEffect:
    data = dict(data)
    cls = _REGISTRY.get(data.pop("kind", ""))
    if cls is None:
        raise ValueError(f"Unknown effect kind in {data}")
    allowed = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in allowed})


# -- element effects ------------------------------------------------------------------


@dataclass(frozen=True)
class ElementEffect:
    effect: StatusEffect
    on_self: bool = False


def element_effect(element: str, attack: int, burst: bool) -> ElementEffect | None:
    """What a talent of the given element applies (skill: base duration,
    burst: +1 duration and, for Cryo, a freeze instead of a slow)."""
    extra = 1 if burst else 0
    element = element.capitalize()
    if element == "Pyro":
        return ElementEffect(DamageOverTime("Burn", 2 + extra, per_action=max(1, round(attack * 0.3))))
    if element == "Dendro":
        return ElementEffect(DamageOverTime("Poison", 3 + extra, per_action=max(1, round(attack * 0.2))))
    if element == "Hydro":
        return ElementEffect(StatModifier("Wet", 2 + extra, True, stat="resist", flat=-0.15))
    if element == "Cryo":
        if burst:
            return ElementEffect(Stun("Frozen", 1))
        return ElementEffect(StatModifier("Chill", 2, True, stat="speed", percent=-0.3))
    if element == "Electro":
        return ElementEffect(StatModifier("Shock", 2 + extra, True, stat="armor", percent=-0.3))
    if element == "Anemo":
        return ElementEffect(StatModifier("Swirl", 2 + extra, True, stat="resist", flat=-0.1))
    if element == "Geo":
        return ElementEffect(StatModifier("Crystallize", 2 + extra, stat="armor", percent=0.3), on_self=True)
    return None


@dataclass
class EffectSet:
    """The effects currently on one character."""

    effects: list[StatusEffect] = field(default_factory=list)

    def apply(self, effect: StatusEffect) -> None:
        for existing in self.effects:
            if existing.name == effect.name:
                existing.duration = max(existing.duration, effect.duration)
                return
        self.effects.append(effect)

    def totals(self, stat: str) -> tuple[float, float]:
        flat = percent = 0.0
        for effect in self.effects:
            f, p = effect.modifiers().get(stat, (0.0, 0.0))
            flat += f
            percent += p
        return flat, percent

    def tick(self) -> list[StatusEffect]:
        """One action passed: shorten durations, return expired effects."""
        for effect in self.effects:
            effect.duration -= 1
        expired = [e for e in self.effects if e.duration <= 0]
        self.effects = [e for e in self.effects if e.duration > 0]
        return expired
