"""CharacterCard — a presentation-ready model (the input of a future
GUI ViewModel) built from a CharacterProfile or a live Character.

Everything a screen needs is already decided here and is plain data:
display strings, the rarity stars and colour, the element colour, stat
bars with their maximum, talent lists with readable type labels and the
picture to show. A GUI only binds these fields to widgets; it never
parses JSON or computes stats. The CLI shows the same card through
IRenderable.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from core.game import Character, CharacterProfile
from infra import IRenderable, IRenderer

ELEMENT_COLORS = {
    "Anemo": "#74C2A8", "Cryo": "#9FD6E3", "Dendro": "#A5C83B", "Electro": "#B08FC2",
    "Geo": "#FAB632", "Hydro": "#4CC2F1", "Pyro": "#EF7A35", "": "#9E9E9E",
}
RARITY_COLORS = {5: "#C8A24B", 4: "#9D7BC4", 3: "#5A8CC8"}
TALENT_LABELS = {"NORMAL_ATTACK": "Normal attack", "ELEMENTAL_SKILL": "Skill",
                 "ELEMENTAL_BURST": "Burst", "passive": "Passive"}

# upper bounds for stat bars (a full bar = this value)
STAT_SCALE = {"HP": 300, "ATK": 50, "ARM": 30, "RES": 1.0, "SPD": 200, "CRIT": 1.0}


@dataclass(frozen=True)
class StatBar:
    label: str
    value: float
    maximum: float
    text: str

    @property
    def ratio(self) -> float:
        return max(0.0, min(1.0, self.value / self.maximum)) if self.maximum else 0.0


@dataclass(frozen=True)
class CharacterCard(IRenderable):
    name: str
    subtitle: str
    stars: str
    rarity_color: str
    element: str
    element_color: str
    source: str
    image_url: str
    stats: tuple[StatBar, ...]
    talents: tuple[tuple[str, str], ...]     # (label, name)
    facts: tuple[tuple[str, str], ...]       # (label, value): nation, weapon, birthday...
    description: str = ""
    links: tuple[tuple[str, str], ...] = field(default=())
    constellations: tuple[str, ...] = ()
    #: local copy of image_url from the ImageCache ("" = not downloaded yet);
    #: a GUI shows this file instead of requesting the URL again
    image_path: str = ""

    def render(self, renderer: IRenderer) -> None:
        renderer.title(f"{self.name}  {self.stars}".rstrip())
        if self.subtitle:
            renderer.text(self.subtitle)
        for bar in self.stats:
            if bar.label == "HP":
                renderer.meter("HP", int(bar.value), int(bar.maximum))
            else:
                renderer.field(bar.label, bar.text)
        for label, value in self.facts:
            renderer.field(label, value)
        if self.talents:
            renderer.bullet_list([f"{name} — {label}" for label, name in self.talents], label="Talents")
        if self.constellations:
            renderer.bullet_list(list(self.constellations), label="Constellations")
        renderer.text(self.description)
        if self.image_path:
            renderer.link("Portrait file", self.image_path)
        for kind, url in self.links:
            renderer.link(kind, url)


def _bars(health: int, max_health: int, attack: int, armor: int, resist: float, speed: int,
          crit: float) -> tuple[StatBar, ...]:
    return (
        StatBar("HP", health, max_health, f"{health}/{max_health}"),
        StatBar("ATK", attack, STAT_SCALE["ATK"], str(attack)),
        StatBar("ARM", armor, STAT_SCALE["ARM"], str(armor)),
        StatBar("RES", resist, STAT_SCALE["RES"], f"{resist:.0%}"),
        StatBar("SPD", speed, STAT_SCALE["SPD"], str(speed)),
        StatBar("CRIT", crit, STAT_SCALE["CRIT"], f"{crit:.0%}"),
    )


class CharacterCardFactory:
    def from_profile(self, profile: CharacterProfile, image_path: str = "") -> CharacterCard:
        element = profile.element.capitalize() if profile.element else ""
        subtitle = " · ".join(p for p in (profile.title, element, profile.weapon_type) if p)
        facts = tuple((label, value) for label, value in (
            ("Nation", profile.nation), ("Affiliation", profile.affiliation),
            ("Birthday", profile.birthday), ("Source", profile.source)) if value)
        talents = tuple((TALENT_LABELS.get(t.type, t.type), t.name) for t in profile.talents + profile.passives)
        talents += tuple(("Ability", a.name) for a in profile.abilities)
        return CharacterCard(
            name=profile.name,
            subtitle=subtitle,
            stars="★" * profile.rarity,
            rarity_color=RARITY_COLORS.get(profile.rarity, "#9E9E9E"),
            element=element,
            element_color=ELEMENT_COLORS.get(element, ELEMENT_COLORS[""]),
            source=profile.source,
            image_url=profile.image,
            stats=_bars(profile.health, profile.health, profile.damage, profile.armor,
                        profile.resist, profile.speed, profile.crit_chance),
            talents=talents,
            facts=facts,
            description=profile.description,
            links=profile.images,
            constellations=profile.constellations,
            image_path=image_path,
        )

    def from_character(self, character: Character, image_path: str = "") -> CharacterCard:
        data = character.data
        links = tuple(data.images.items())
        element = data.vision
        return CharacterCard(
            name=character.name,
            subtitle=" · ".join(p for p in (data.title, element, data.weapon_type) if p),
            stars="★" * data.rarity,
            rarity_color=RARITY_COLORS.get(data.rarity, "#9E9E9E"),
            element=element,
            element_color=ELEMENT_COLORS.get(element, ELEMENT_COLORS[""]),
            source="api" if data.slug else "custom",
            image_url=next((url for kind, url in links if kind == "card"), links[0][1] if links else ""),
            stats=_bars(character.health, character.max_health, character.attack_power, character.armor,
                        character.resist, character.speed, character.crit_chance),
            talents=tuple((TALENT_LABELS.get(getattr(a, "talent_type", ""), "Ability"), name)
                          for name, a in character.abilities_map.items()),
            facts=tuple((label, value) for label, value in (("Nation", data.nation),) if value),
            description=data.description,
            links=links,
            image_path=image_path,
        )
