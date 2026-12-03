"""Translates API DTOs (infra) into game objects (core).

Keeping this in its own class means neither side knows about the other:
GenshinApiClient doesn't know what a Character is, and Character
doesn't know the JSON shape of the remote API.
"""

from __future__ import annotations

from core.game import ELEMENTS, Character, CharacterProfile, Item, ItemData, ProfileBuilder, TalentProfile
from infra import CharacterDto, WeaponDto

from .stat_generator import StatGenerator


class GenshinMapper:
    WEAPON_ATTACK_DIVISOR = 5

    def __init__(self, stat_generator: StatGenerator, builder: ProfileBuilder | None = None) -> None:
        self._stats = stat_generator
        self._builder = builder or ProfileBuilder()

    def to_profile(self, dto: CharacterDto) -> CharacterProfile:
        """API DTO -> CharacterProfile. The API has no combat stats, so
        they are rolled by rarity (StatGenerator)."""
        stats = self._stats.generate(dto.rarity)
        vision = dto.vision if dto.vision.capitalize() in ELEMENTS else ""
        return CharacterProfile(
            name=dto.name,
            health=stats.health,
            damage=stats.attack_power,
            armor=stats.armor,
            resist=stats.resist,
            speed=stats.speed,
            crit_chance=stats.crit_chance,
            source="api",
            slug=dto.slug,
            title=dto.title,
            element=vision,
            weapon_type=dto.weapon_type,
            rarity=dto.rarity,
            nation=dto.nation,
            affiliation=dto.affiliation,
            birthday=dto.birthday,
            description=dto.description,
            talents=tuple(TalentProfile(t.name, t.type, t.description, t.unlock) for t in dto.talents),
            passives=tuple(TalentProfile(t.name, "passive", t.description, t.unlock) for t in dto.passive_talents),
            constellations=tuple(f"C{c.level} {c.name}" for c in dto.constellations),
            images=dto.images,
        )

    def to_character(self, dto: CharacterDto) -> Character:
        return self._builder.build(self.to_profile(dto))

    def to_item(self, dto: WeaponDto) -> Item:
        attack_bonus = max(1, dto.base_attack // self.WEAPON_ATTACK_DIVISOR)
        passive = f"{dto.passive_name}: {dto.passive_desc}" if dto.passive_name else dto.passive_desc
        description = " · ".join(part for part in (dto.sub_stat, passive) if part)
        return Item(
            ItemData(
                name=dto.name,
                stat_modifiers={"attack_power": attack_bonus},
                item_type=dto.type,
                rarity=dto.rarity,
                description=description,
                images=dict(dto.images),
            )
        )
