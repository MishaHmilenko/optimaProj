"""Character wraps CharacterData; all behaviour (combat, equipping,
learning abilities) lives here, state lives in the model."""

from __future__ import annotations

import copy
from dataclasses import replace
from typing import TYPE_CHECKING

from infra.rendering import IRenderable, IRenderer

from .combat import DEFAULT_RULES, CombatRules, DamageReport, DamageType, Hit
from .effects import EffectSet, StatusEffect
from .models import CharacterData

if TYPE_CHECKING:
    from .abilities import Ability
    from .items import Item


class CharacterMemento:
    """MEMENTO: an opaque snapshot of a Character's state.

    It has no public attributes or methods - nothing outside Character
    can read or change what it holds. Only Character (the originator)
    creates it in save_state() and reads it back in restore_state().
    Whoever stores mementos (a command, an undo history) just keeps them.
    """

    __slots__ = ("_data", "_abilities", "_equipment", "_defending", "_effects", "_cooldowns")

    def __init__(self, data: CharacterData, abilities: dict, equipment: list, defending: bool,
                 effects: list | None = None, cooldowns: dict | None = None) -> None:
        self._data = data
        self._abilities = abilities
        self._equipment = equipment
        self._defending = defending
        self._effects = effects or []
        self._cooldowns = cooldowns or {}


class Character(IRenderable):
    """Base stats live in CharacterData (items change them permanently);
    effective stats = base stats modified by active status effects."""

    def __init__(self, data: CharacterData) -> None:
        self.data = data
        self._abilities: dict[str, "Ability"] = {}
        self._equipment: list["Item"] = []
        self._defending = False
        self._effects = EffectSet()
        self._cooldowns: dict[str, int] = {}
        #: the rules this character currently fights under (a Battle sets its own)
        self.rules: CombatRules = DEFAULT_RULES
        #: breakdown of the last damage taken (read by the battle log)
        self.last_damage: DamageReport | None = None

    @property
    def name(self) -> str:
        return self.data.name

    @property
    def health(self) -> int:
        return self.data.health

    @property
    def max_health(self) -> int:
        return self.data.max_health

    # -- effective stats ---------------------------------------------------------

    def _effective(self, stat: str, base: float) -> float:
        flat, percent = self._effects.totals(stat)
        return max(0.0, (base + flat) * (1 + percent))

    @property
    def armor(self) -> int:
        return round(self._effective("armor", self.data.armor))

    @property
    def attack_power(self) -> int:
        return round(self._effective("attack_power", self.data.attack_power))

    @property
    def resist(self) -> float:
        return round(self._effective("resist", self.data.resist), 4)

    @property
    def speed(self) -> int:
        return max(1, round(self._effective("speed", self.data.speed)))

    @property
    def crit_chance(self) -> float:
        return min(1.0, self._effective("crit_chance", self.data.crit_chance))

    @property
    def is_alive(self) -> bool:
        return self.data.health > 0

    @property
    def abilities(self) -> tuple[str, ...]:
        return tuple(self._abilities)

    @property
    def abilities_map(self) -> dict[str, "Ability"]:
        return dict(self._abilities)

    @property
    def equipment(self) -> tuple["Item", ...]:
        return tuple(self._equipment)

    # -- combat ------------------------------------------------------------------

    def make_hit(self, amount: float, damage_type: DamageType = DamageType.PHYSICAL,
                 armor_penetration: float = 0.0, resist_penetration: float = 0.0, source: str = "") -> Hit:
        """A hit sent by this character: carries its crit stats."""
        return Hit(amount, damage_type, armor_penetration, resist_penetration,
                   self.crit_chance, self.data.crit_damage, source)

    def take_hit(self, hit: Hit) -> DamageReport:
        report = self.rules.resolve(hit, self.armor, self.resist, self._defending)
        self.data.health = max(self.data.health - report.final, 0)
        self.last_damage = report
        return report

    def take_damage(self, amount: int, ignore_armor: bool = False,
                     armor_penetration: float = 0.0) -> int:
        """Shortcut kept from the earlier practicals: physical damage, or
        magical (ignores armor) when ignore_armor is set."""
        damage_type = DamageType.MAGICAL if ignore_armor else DamageType.PHYSICAL
        return self.take_hit(Hit(amount, damage_type, armor_penetration)).final

    # -- effects and cooldowns ---------------------------------------------------------

    @property
    def effects(self) -> tuple[StatusEffect, ...]:
        return tuple(self._effects.effects)

    def apply_effect(self, effect: StatusEffect) -> None:
        self._effects.apply(effect)

    def tick_effects(self) -> list[StatusEffect]:
        return self._effects.tick()

    def clear_effects(self) -> None:
        self._effects = EffectSet()
        self._cooldowns.clear()

    @property
    def cooldowns(self) -> dict[str, int]:
        return {name: turns for name, turns in self._cooldowns.items() if turns > 0}

    def cooldown_of(self, ability_name: str) -> int:
        return self._cooldowns.get(ability_name, 0)

    def start_cooldown(self, ability_name: str, actions: int) -> None:
        if actions > 0:
            self._cooldowns[ability_name] = actions

    def tick_cooldowns(self) -> None:
        self._cooldowns = {name: left - 1 for name, left in self._cooldowns.items() if left > 1}

    def heal(self, amount: int) -> int:
        before = self.data.health
        self.data.health = min(self.data.health + amount, self.data.max_health)
        return self.data.health - before

    @property
    def is_defending(self) -> bool:
        return self._defending

    def defend(self) -> None:
        self._defending = True

    def reset_defense(self) -> None:
        self._defending = False

    def learn_ability(self, ability: "Ability") -> None:
        self._abilities[ability.name] = ability

    def has_ability(self, name: str) -> bool:
        return name in self._abilities

    def get_ability(self, name: str) -> "Ability":
        try:
            return self._abilities[name]
        except KeyError:
            raise ValueError(f"{self.name} does not know '{name}'") from None

    def can_equip(self, item: "Item") -> bool:
        """A typed item (e.g. a "Sword") only fits a character trained
        in that weapon type. Untyped items, or characters without a
        weapon type, have no restriction."""
        item_type = item.data.item_type
        own_type = self.data.weapon_type
        return not item_type or not own_type or item_type == own_type

    def equip(self, item: "Item") -> None:
        if not self.can_equip(item):
            raise ValueError(
                f"{self.name} cannot equip {item.name}: "
                f"needs {self.data.weapon_type}, item is {item.data.item_type}"
            )
        self._equipment.append(item)
        for stat, bonus in item.stat_modifiers.items():
            if stat == "health":
                self.data.max_health += bonus
                self.data.health += bonus
            elif stat == "armor":
                self.data.armor += bonus
            elif stat == "attack_power":
                self.data.attack_power += bonus
            else:
                raise ValueError(f"Unknown stat modifier: {stat}")
        if item.granted_ability is not None:
            self.learn_ability(item.granted_ability)

    # -- MEMENTO: originator side ----------------------------------------------

    def save_state(self) -> CharacterMemento:
        """Snapshot everything an action can change: stats (inside the
        data model), known abilities, equipment and the defend flag.
        Items and abilities are shared, unmodified objects, so copying
        the containers that hold them is enough."""
        return CharacterMemento(
            replace(self.data),
            dict(self._abilities),
            list(self._equipment),
            self._defending,
            copy.deepcopy(self._effects.effects),
            dict(self._cooldowns),
        )

    def restore_state(self, memento: CharacterMemento) -> None:
        self.data = replace(memento._data)
        self._abilities = dict(memento._abilities)
        self._equipment = list(memento._equipment)
        self._defending = memento._defending
        self._effects = EffectSet(copy.deepcopy(memento._effects))
        self._cooldowns = dict(memento._cooldowns)

    def clone(self) -> "Character":
        """An independent copy (own stats; shared, immutable items and
        abilities). Used for battles, so the catalog stays untouched."""
        twin = Character(replace(self.data))
        twin.restore_state(self.save_state())
        twin.rules = self.rules
        return twin

    def restore_equipment(self, item: "Item") -> None:
        """Attach an item without re-applying its stat modifiers.

        Used only by the Data layer when loading a saved character: its
        CharacterData already reflects every bonus that was in effect
        when it was saved, so calling equip() again would double-apply
        them. Gameplay code should always use equip(), never this."""
        self._equipment.append(item)

    def render(self, renderer: IRenderer) -> None:
        data = self.data
        renderer.title(f"{self.name} — {data.title}" if data.title else self.name)
        renderer.meter("HP", self.health, self.max_health)
        renderer.field("Attack", self.attack_power)
        renderer.field("Armor", self.armor)
        renderer.field("Resist", f"{self.resist:.0%}")
        renderer.field("Speed", self.speed)
        if self.crit_chance:
            renderer.field("Crit", f"{self.crit_chance:.0%} (+{data.crit_damage:.0%} dmg)")
        if self.effects:
            renderer.bullet_list([e.describe() for e in self.effects], label="Effects")
        for label, value in (("Vision", data.vision), ("Weapon", data.weapon_type),
                             ("Rarity", "★" * data.rarity), ("Nation", data.nation)):
            if value:
                renderer.field(label, value)
        if data.description:
            renderer.text(data.description)
        renderer.bullet_list(list(self.abilities) or ["(none)"], label="Abilities")
        renderer.bullet_list([item.name for item in self.equipment] or ["(none)"], label="Equipment")
        for kind, url in data.images.items():
            renderer.link(kind, url)

    def __str__(self) -> str:
        return (f"{self.name} [HP: {self.health}/{self.max_health}, "
                f"Armor: {self.armor}, Attack: {self.attack_power}]")
