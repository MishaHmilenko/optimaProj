"""Custom character profiles in JSON — the "load new characters" source
that does not need the remote API.

File format: a list of objects (or {"characters": [...]})

    {
      "name": "Ragnar", "health": 150, "damage": 22,
      "armor": 8, "resist": 0.1, "speed": 95,             # optional, defaults in CharacterProfile
      "crit_chance": 0.1, "element": "Pyro", "weapon_type": "Claymore",
      "description": "...", "image": "https://...",
      "talents":   [{"name": "Flame Cleave", "type": "ELEMENTAL_SKILL"}],
      "abilities": [{"kind": "power_strike", "bonus_damage": 12}]
    }

Every entry is validated; problems are reported with the entry index so
the user knows what to fix. One bad entry does not hide the good ones.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from core.game import AbilityFactory, AbilityKind, CharacterProfile, TalentProfile
from core.game.models import AbilityData

_PROFILE_FIELDS = {f.name for f in fields(CharacterProfile)}
_SIMPLE = _PROFILE_FIELDS - {"talents", "passives", "constellations", "abilities", "images", "source"}


@dataclass(frozen=True)
class ProfileLoadReport:
    profiles: list[CharacterProfile]
    errors: list[str]


class ProfileRepository:
    def load(self, path: str) -> ProfileLoadReport:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = raw.get("characters", []) if isinstance(raw, dict) else raw
        if not isinstance(entries, list):
            raise ValueError(f"{path}: expected a list of characters")
        profiles, errors = [], []
        for index, entry in enumerate(entries, start=1):
            try:
                profiles.append(self.parse(entry))
            except (ValueError, TypeError, KeyError) as exc:
                errors.append(f"#{index}: {exc}")
        return ProfileLoadReport(profiles, errors)

    def parse(self, entry: dict) -> CharacterProfile:
        if not isinstance(entry, dict):
            raise ValueError("entry must be an object")
        unknown = set(entry) - _SIMPLE - {"talents", "abilities", "image", "images"}
        if unknown:
            raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
        values = {key: entry[key] for key in _SIMPLE if key in entry}
        for key in ("health", "damage", "armor", "speed", "rarity"):
            if key in values:
                values[key] = int(values[key])
        for key in ("resist", "crit_chance", "crit_damage"):
            if key in values:
                values[key] = float(values[key])
        if "name" not in values or "health" not in values or "damage" not in values:
            raise ValueError("'name', 'health' and 'damage' are required")
        images = dict(entry.get("images", {}))
        if entry.get("image"):
            images["image"] = str(entry["image"])
        return CharacterProfile(
            **values,
            source="custom",
            talents=tuple(self._talent(t) for t in entry.get("talents", [])),
            abilities=tuple(self._ability(a) for a in entry.get("abilities", [])),
            images=tuple(images.items()),
        )

    @staticmethod
    def _talent(raw: dict) -> TalentProfile:
        kind = str(raw.get("type", "NORMAL_ATTACK")).upper()
        if kind not in ("NORMAL_ATTACK", "ELEMENTAL_SKILL", "ELEMENTAL_BURST"):
            raise ValueError(f"unknown talent type '{kind}'")
        return TalentProfile(str(raw["name"]), kind, str(raw.get("description", "")))

    @staticmethod
    def _ability(raw: dict) -> AbilityData:
        raw = dict(raw)
        kind = AbilityKind(raw.pop("kind"))
        if kind is AbilityKind.TALENT:
            raise ValueError("use 'talents' for talents")
        params = {k: str(v) for k, v in raw.items()}
        ability = AbilityFactory().create(kind, **params)  # validates the parameters
        return ability.to_data()

    def save(self, path: str, profiles: list[CharacterProfile]) -> None:
        def to_json(profile: CharacterProfile) -> dict:
            data = {k: v for k, v in asdict(profile).items() if k in _SIMPLE and v not in ("", None)}
            data["talents"] = [{"name": t.name, "type": t.type, "description": t.description}
                               for t in profile.talents]
            data["abilities"] = [{"kind": a.kind, **a.params} for a in profile.abilities]
            data["images"] = dict(profile.images)
            return data

        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps([to_json(p) for p in profiles], ensure_ascii=False, indent=2),
                              encoding="utf-8")
