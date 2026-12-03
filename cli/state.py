"""State shared by the characters-mode strategies.

Catalog         id-addressable storage of the user's characters, items
                and abilities (ids like c1, i1, a1; names work too).
CharactersContext  everything the strategies need, passed in once by the
                composition root (cli/app.py) - strategies never build
                their own dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from core.game import DEFAULT_CONFIG, Battle, Character, CombatStatistics, Game, GameConfig, Item
from data import BattleRepository, ProfileRepository, Repository, ResultsRepository, SaveRepository
from infra import CachingHttpClient
from services import GenshinService

from .framework import CommandError


class Catalog:
    """CLI-only id-addressable storage for characters, items and abilities."""

    def __init__(self) -> None:
        self.characters: dict[str, Character] = {}
        self.items: dict[str, Item] = {}
        self.abilities: dict[str, object] = {}
        self._counters: dict[str, int] = {}
        #: True when there are changes that were not saved yet
        self.dirty = False

    def _next_id(self, prefix: str) -> str:
        self._counters[prefix] = self._counters.get(prefix, 0) + 1
        key = f"{prefix}{self._counters[prefix]}"
        store = {"c": self.characters, "i": self.items, "a": self.abilities}[prefix]
        return key if key not in store else self._next_id(prefix)

    def add_character(self, character: Character, display_id: str | None = None) -> str:
        key = display_id or self._next_id("c")
        self.dirty = True
        self.characters[key] = character
        self.characters.setdefault(character.name, character)
        return key

    def add_item(self, item: Item, display_id: str | None = None) -> str:
        key = display_id or self._next_id("i")
        self.dirty = True
        self.items[key] = item
        self.items.setdefault(item.name, item)
        return key

    def add_ability(self, ability, display_id: str | None = None) -> str:
        key = display_id or self._next_id("a")
        self.dirty = True
        self.abilities[key] = ability
        self.abilities.setdefault(ability.name, ability)
        return key

    def find_character(self, key: str) -> Character | None:
        return self.characters.get(key)

    def find_item(self, key: str) -> Item | None:
        return self.items.get(key)

    def find_ability(self, key: str):
        return self.abilities.get(key)

    def unique_characters(self):
        seen: set[int] = set()
        for character in self.characters.values():
            if id(character) in seen:
                continue
            seen.add(id(character))
            yield character

    def unique_entries(self, store: dict):
        seen: set[int] = set()
        for key, obj in store.items():
            if id(obj) in seen:
                continue
            seen.add(id(obj))
            yield key, obj

    def key_of(self, store: dict, obj: object) -> str:
        """The display id (first key) of an object in a store."""
        return next(key for key, value in store.items() if value is obj)

    def remove_character(self, key: str) -> Character | None:
        character = self.characters.get(key)
        if character is None:
            return None
        for alias in [k for k, v in self.characters.items() if v is character]:
            del self.characters[alias]
        self.dirty = True
        return character

    def require_character(self, key: str) -> Character:
        character = self.find_character(key)
        if character is None:
            raise CommandError(f"No such character: {key}. See 'ls char'.")
        return character

    def clear(self) -> None:
        self.characters.clear()
        self.items.clear()
        self.abilities.clear()
        self._counters.clear()


@dataclass
class CharactersContext:
    catalog: Catalog
    game: Game
    repository: Repository
    service: GenshinService | None = None
    battles: BattleRepository = field(default_factory=BattleRepository)
    results: ResultsRepository = field(default_factory=lambda: ResultsRepository("saves/results.json"))
    stats: CombatStatistics = field(default_factory=CombatStatistics)
    saves: SaveRepository = field(default_factory=lambda: SaveRepository("saves"))
    #: slot used by `save` / `load` without arguments
    default_slot: str = "main"
    #: disk cache of API responses (None in offline mode)
    api_cache: CachingHttpClient | None = None
    profiles: ProfileRepository = field(default_factory=ProfileRepository)
    config: GameConfig = DEFAULT_CONFIG
    config_path: str = ""
    #: the most recent battle (running or finished) - for `game log`
    last_battle: Battle | None = None
    #: the battle being fought right now (saved together with the catalog)
    active_battle: Battle | None = None

    def catalog_entries(self) -> dict:
        catalog = self.catalog
        return {
            "characters": list(catalog.unique_entries(catalog.characters)),
            "items": list(catalog.unique_entries(catalog.items)),
            "abilities": list(catalog.unique_entries(catalog.abilities)),
        }

    def save_game(self, target: str, kind: str = "manual"):
        return self.saves.save(target, battle=self.active_battle, kind=kind, **self.catalog_entries())

    def restore_catalog(self, loaded) -> None:
        catalog = self.catalog
        catalog.clear()
        for key, ability in loaded.abilities:
            catalog.add_ability(ability, display_id=key)
        for key, item in loaded.items:
            catalog.add_item(item, display_id=key)
        for key, character in loaded.characters:
            catalog.add_character(character, display_id=key)
        catalog.dirty = False

    def __post_init__(self) -> None:
        # Observer: statistics are one more subscriber to game events.
        self.game.subscribe(self.stats)
