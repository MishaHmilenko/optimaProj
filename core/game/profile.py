"""CharacterProfile — the single input model of a playable character.

A profile is *where a character comes from*: the remote database (built
by services.GenshinMapper from an API DTO) or a custom JSON file
(data.ProfileRepository). Everything downstream - the game (via
ProfileBuilder -> Character) and the future GUI (via
services.CharacterCard) - works with profiles, never with raw JSON.

ProfileBuilder (Builder/Factory) turns a profile into a live Character
with its abilities, so neither source needs to know about Character.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .abilities import TalentAbility
from .ability_factory import AbilityFactory
from .character import Character
from .config import DEFAULT_CONFIG, GameConfig
from .models import AbilityData, CharacterData

ELEMENTS = ("Anemo", "Cryo", "Dendro", "Electro", "Geo", "Hydro", "Pyro")


@dataclass(frozen=True)
class TalentProfile:
    name: str
    type: str                # NORMAL_ATTACK | ELEMENTAL_SKILL | ELEMENTAL_BURST | passive
    description: str = ""
    unlock: str = ""


@dataclass(frozen=True)
class CharacterProfile:
    name: str
    health: int
    damage: int
    armor: int = 0
    resist: float = 0.0
    speed: int = 100
    crit_chance: float = 0.0
    crit_damage: float = 0.5
    source: str = "custom"   # "api" | "custom"
    slug: str = ""
    title: str = ""
    element: str = ""
    weapon_type: str = ""
    rarity: int = 0
    nation: str = ""
    affiliation: str = ""
    birthday: str = ""
    description: str = ""
    talents: tuple[TalentProfile, ...] = ()
    passives: tuple[TalentProfile, ...] = ()
    constellations: tuple[str, ...] = ()
    abilities: tuple[AbilityData, ...] = ()   # basic abilities (custom characters)
    images: tuple[tuple[str, str], ...] = field(default=())

    def __post_init__(self) -> None:
        problems = self.problems()
        if problems:
            raise ValueError(f"Invalid profile '{self.name}': " + "; ".join(problems))

    def problems(self) -> list[str]:
        result = []
        if not self.name.strip():
            result.append("name is empty")
        if self.health <= 0:
            result.append("health must be positive")
        if self.damage < 0 or self.armor < 0:
            result.append("damage and armor cannot be negative")
        if not 0 <= self.resist < 1:
            result.append("resist must be in [0, 1)")
        if self.speed <= 0:
            result.append("speed must be positive")
        if not 0 <= self.crit_chance <= 1:
            result.append("crit_chance must be in [0, 1]")
        if self.element and self.element.capitalize() not in ELEMENTS:
            result.append(f"unknown element '{self.element}'")
        return result

    @property
    def image(self) -> str:
        """The best picture for a card: card art, then icon, then anything."""
        links = dict(self.images)
        for kind in ("card", "icon-big", "icon", "image"):
            if links.get(kind):
                return links[kind]
        return next(iter(links.values()), "")


class ProfileBuilder:
    def __init__(self, config: GameConfig = DEFAULT_CONFIG) -> None:
        self._config = config
        self._abilities = AbilityFactory()

    def build(self, profile: CharacterProfile) -> Character:
        character = Character(CharacterData(
            name=profile.name,
            max_health=profile.health,
            health=profile.health,
            armor=profile.armor,
            attack_power=profile.damage,
            title=profile.title,
            vision=profile.element.capitalize() if profile.element else "",
            weapon_type=profile.weapon_type,
            rarity=profile.rarity,
            nation=profile.nation,
            description=profile.description,
            slug=profile.slug,
            images=dict(profile.images),
            resist=profile.resist,
            speed=profile.speed,
            crit_chance=profile.crit_chance,
            crit_damage=profile.crit_damage,
        ))
        for talent in profile.talents:
            character.learn_ability(TalentAbility.for_type(
                talent.name, talent.description, talent.type, character.data.vision, self._config))
        for data in profile.abilities:
            character.learn_ability(self._abilities.from_data(data))
        return character
