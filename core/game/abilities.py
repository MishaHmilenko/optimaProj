"""Abilities: compute an effect and return a description (AbilityResult)
instead of printing. Each concrete ability also knows how to describe
itself as a pure AbilityData model, for persistence.

TEMPLATE METHOD: Ability.use() is the fixed algorithm shared by every
ability -

    1. check the target (if this ability needs one)
    2. pick who is affected (the target, or the user for self-casts)
    3. apply the effect                     -> _apply()     (varies)
    4. describe what happened               -> _describe()  (varies)
    5. side effects (status effects)        -> _after()     (optional hook)

Subclasses can't reorder or skip steps; they only fill in the two
varying ones (plus the requires_target flag). Before this refactor each
ability repeated the target check and result wrapping in its own use().
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .combat import DamageType
from .config import DEFAULT_CONFIG, GameConfig
from .effects import DamageOverTime, element_effect
from .models import AbilityData

if TYPE_CHECKING:
    from .character import Character


@dataclass(frozen=True)
class AbilityResult:
    message: str


class Ability(ABC):
    name: str = "Ability"
    requires_target: bool = True
    damage_type: DamageType = DamageType.PHYSICAL
    #: own actions to wait before the ability can be used again (battle only)
    cooldown: int = 0
    description: str = ""

    def use(self, user: "Character", target: "Character | None" = None) -> AbilityResult:
        """The template method - not meant to be overridden."""
        if self.requires_target and target is None:
            raise ValueError(f"{self.name} requires a target")
        recipient = target or user
        amount = self._apply(user, recipient)
        message = self._describe(user, recipient, amount)
        extra = self._after(user, recipient)
        return AbilityResult(f"{message} {extra}" if extra else message)

    @abstractmethod
    def _apply(self, user: "Character", recipient: "Character") -> int:
        """Perform the effect; return the amount of damage/healing done."""
        raise NotImplementedError

    def _describe(self, user: "Character", recipient: "Character", amount: int) -> str:
        """Default wording for damaging abilities; others override it."""
        return f"{user.name} uses {self.name} on {recipient.name} for {amount} damage!"

    def _after(self, user: "Character", recipient: "Character") -> str | None:
        """Optional step: apply status effects; return a note for the log."""
        return None

    @abstractmethod
    def to_data(self) -> AbilityData:
        """Describe this ability as a plain, serializable model."""
        raise NotImplementedError


class PowerStrike(Ability):
    """Physical: attack + bonus, ignores half of the target's armor."""

    name = "Power Strike"
    cooldown = 1

    def __init__(self, bonus_damage: int = 10) -> None:
        self.bonus_damage = bonus_damage

    def _apply(self, user: "Character", recipient: "Character") -> int:
        hit = user.make_hit(user.attack_power + self.bonus_damage, DamageType.PHYSICAL,
                            armor_penetration=0.5, source=self.name)
        return recipient.take_hit(hit).final

    def to_data(self) -> AbilityData:
        return AbilityData(kind="power_strike", name=self.name, params={"bonus_damage": str(self.bonus_damage)})


class HealingLight(Ability):
    name = "Healing Light"
    requires_target = False  # heals the user when cast without a target
    cooldown = 2

    def __init__(self, amount: int = 15) -> None:
        self.amount = amount

    def _apply(self, user: "Character", recipient: "Character") -> int:
        return recipient.heal(self.amount)

    def _describe(self, user: "Character", recipient: "Character", amount: int) -> str:
        return f"{user.name} casts {self.name} on {recipient.name}, healing {amount} HP."

    def to_data(self) -> AbilityData:
        return AbilityData(kind="healing_light", name=self.name, params={"amount": str(self.amount)})


class TalentAbility(Ability):
    """A named talent imported from the character database.

    The remote data only describes talents in prose, so the combat
    effect is derived from the talent type (GameConfig):
      * damage = attack * multiplier (normal attack < skill < burst);
      * normal attacks are physical, skills and bursts are elemental
        (magical) and apply the element's status effect;
      * skills and bursts have cooldowns."""

    MULTIPLIERS = dict(DEFAULT_CONFIG.talent_multipliers)

    def __init__(self, name: str, description: str, talent_type: str, multiplier: float,
                 element: str = "", cooldown: int = 0) -> None:
        self.name = name
        self.description = description
        self.talent_type = talent_type
        self.multiplier = multiplier
        self.element = element
        self.cooldown = cooldown
        self.damage_type = DamageType.PHYSICAL if self.is_normal_attack else DamageType.MAGICAL

    @classmethod
    def for_type(cls, name: str, description: str, talent_type: str, element: str = "",
                 config: GameConfig = DEFAULT_CONFIG) -> "TalentAbility":
        return cls(name, description, talent_type, config.talent_multipliers.get(talent_type, 1.0),
                   element, config.talent_cooldowns.get(talent_type, 0))

    @property
    def is_normal_attack(self) -> bool:
        return self.talent_type not in ("ELEMENTAL_SKILL", "ELEMENTAL_BURST")

    def _apply(self, user: "Character", recipient: "Character") -> int:
        hit = user.make_hit(user.attack_power * self.multiplier, self.damage_type, source=self.name)
        return recipient.take_hit(hit).final

    def _after(self, user: "Character", recipient: "Character") -> str | None:
        if self.is_normal_attack or not self.element:
            return None
        reaction = element_effect(self.element, user.attack_power, self.talent_type == "ELEMENTAL_BURST")
        if reaction is None:
            return None
        holder = user if reaction.on_self else recipient
        if not holder.is_alive:
            return None
        holder.apply_effect(reaction.effect)
        return f"[{reaction.effect.name} on {holder.name}]"

    def to_data(self) -> AbilityData:
        return AbilityData(
            kind="talent",
            name=self.name,
            params={
                "name": self.name,
                "description": self.description,
                "talent_type": self.talent_type,
                "multiplier": str(self.multiplier),
                "element": self.element,
                "cooldown": str(self.cooldown),
            },
        )


class Fireball(Ability):
    """Magical: fixed damage (ignores armor) and sets the target on fire."""

    name = "Fireball"
    damage_type = DamageType.MAGICAL
    cooldown = 2

    def __init__(self, damage: int = 25) -> None:
        self.damage = damage

    def _apply(self, user: "Character", recipient: "Character") -> int:
        return recipient.take_hit(user.make_hit(self.damage, DamageType.MAGICAL, source=self.name)).final

    def _after(self, user: "Character", recipient: "Character") -> str | None:
        if not recipient.is_alive:
            return None
        recipient.apply_effect(DamageOverTime("Burn", 2, per_action=max(1, self.damage // 5)))
        return f"[Burn on {recipient.name}]"

    def _describe(self, user: "Character", recipient: "Character", amount: int) -> str:
        return f"{user.name} hurls a {self.name} at {recipient.name} for {amount} damage!"

    def to_data(self) -> AbilityData:
        return AbilityData(kind="fireball", name=self.name, params={"damage": str(self.damage)})
