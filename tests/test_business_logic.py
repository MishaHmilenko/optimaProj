"""Business logic of practical 14: damage formulas, status effects,
speed-based turn order, cooldowns, turn history, saving a battle,
GameConfig, character profiles (API JSON and custom files) and the
presentation card for the GUI."""

import json
import random

import pytest

from core.game import (
    DEFAULT_CONFIG,
    Battle,
    Character,
    CharacterData,
    CharacterProfile,
    CombatRules,
    DamageOverTime,
    DamageType,
    Decision,
    EnemyAI,
    Fireball,
    Game,
    GameConfig,
    Hit,
    PowerStrike,
    ProfileBuilder,
    StatModifier,
    Stun,
    TalentAbility,
    Timeline,
    effect_from_dict,
    element_effect,
)
from data import BattleRepository, ConfigRepository, ProfileRepository
from services import CharacterCardFactory

from .doubles import FakeDisplayer


def make(name="C", hp=100, attack=10, armor=0, resist=0.0, speed=100, crit=0.0, vision=""):
    return Character(CharacterData(name, hp, hp, armor, attack, resist=resist, speed=speed,
                                   crit_chance=crit, vision=vision))


class NoCrit(random.Random):
    def random(self):
        return 0.99


class AlwaysCrit(random.Random):
    def random(self):
        return 0.0


@pytest.fixture
def rules():
    return CombatRules(DEFAULT_CONFIG, NoCrit())


# -- damage formulas (design doc 5.2) -----------------------------------------------


@pytest.mark.parametrize("raw, armor, resist, expected", [
    (30, 10, 0.0, 20),     # armor is subtracted
    (30, 10, 0.25, 15),    # then resist: 20 * 0.75
    (10, 15, 0.5, 0),      # armor blocks everything -> resist is not applied
    (25, 0, 0.95, 2),      # resist is capped at 90%: floor(25 * 0.1)
])
def test_physical_damage(rules, raw, armor, resist, expected):
    report = rules.resolve(Hit(raw), armor=armor, resist=resist, defending=False)

    assert report.final == expected


def test_fully_blocked_hit_is_reported(rules):
    report = rules.resolve(Hit(10), armor=15, resist=0, defending=False)

    assert report.fully_blocked and report.blocked_by_armor == 10


def test_magic_ignores_armor_but_resist_works_better(rules):
    report = rules.resolve(Hit(40, DamageType.MAGICAL), armor=50, resist=0.2, defending=False)

    # resist 0.2 * 1.5 = 0.3 -> 40 * 0.7 = 28
    assert report.final == 28 and report.blocked_by_armor == 0 and report.resisted == 12


def test_penetration(rules):
    physical = rules.resolve(Hit(30, armor_penetration=0.5), armor=20, resist=0, defending=False)
    magical = rules.resolve(Hit(40, DamageType.MAGICAL, resist_penetration=0.2), armor=0, resist=0.2,
                            defending=False)

    assert physical.final == 20          # 30 - 20 * 0.5
    assert magical.final == 36           # resist 0.3 - 0.2 = 0.1 -> 40 * 0.9


def test_true_damage_ignores_everything(rules):
    assert rules.resolve(Hit(17, DamageType.TRUE), armor=99, resist=0.8, defending=False).final == 17


def test_defend_halves_damage(rules):
    report = rules.resolve(Hit(31), armor=1, resist=0, defending=True)

    assert report.final == 15 and report.reduced_by_defend == 15


def test_crit_multiplies_raw_damage():
    report = CombatRules(DEFAULT_CONFIG, AlwaysCrit()).resolve(
        Hit(20, crit_chance=0.1, crit_damage=0.5), armor=5, resist=0, defending=False)

    assert report.crit and report.raw == 30 and report.final == 25


def test_config_changes_the_rules():
    rules = CombatRules(GameConfig(magic_resist_factor=1.0, defend_multiplier=0.25), NoCrit())

    assert rules.resolve(Hit(40, DamageType.MAGICAL), 0, 0.5, False).final == 20
    assert rules.resolve(Hit(40), 0, 0, True).final == 10


def test_heal_formula():
    rules = CombatRules()
    assert rules.heal_amount(30) == 15 and rules.heal_amount(4) == 10


# -- effects (5.3) --------------------------------------------------------------------


def test_stat_modifiers_use_one_formula():
    c = make(attack=20, armor=10, speed=100)
    c.apply_effect(StatModifier("Rage", 2, stat="attack_power", flat=5, percent=0.2))
    c.apply_effect(StatModifier("Shock", 2, True, stat="armor", percent=-0.3))
    c.apply_effect(StatModifier("Chill", 2, True, stat="speed", percent=-0.3))

    assert c.attack_power == 30      # (20 + 5) * 1.2
    assert c.armor == 7
    assert c.speed == 70
    assert c.data.attack_power == 20  # base stats untouched


def test_effects_expire_and_refresh():
    c = make()
    c.apply_effect(StatModifier("Wet", 2, True, stat="resist", flat=-0.15))
    c.apply_effect(StatModifier("Wet", 3, True, stat="resist", flat=-0.15))  # refresh, no stack

    assert len(c.effects) == 1 and c.effects[0].duration == 3
    c.tick_effects(), c.tick_effects()
    assert [e.name for e in c.tick_effects()] == ["Wet"] and c.effects == ()


def test_damage_over_time_uses_the_damage_formula():
    c = make(resist=0.2)
    report_text = DamageOverTime("Burn", 2, per_action=10).on_action_start(c)

    assert c.health == 100 - 7       # magical: resist 0.3 -> floor(10 * 0.7)
    assert "Burn" in report_text


@pytest.mark.parametrize("element, name, on_self", [
    ("Pyro", "Burn", False), ("Dendro", "Poison", False), ("Hydro", "Wet", False),
    ("Cryo", "Chill", False), ("Electro", "Shock", False), ("Anemo", "Swirl", False),
    ("Geo", "Crystallize", True),
])
def test_element_effects(element, name, on_self):
    effect = element_effect(element, attack=20, burst=False)

    assert effect.effect.name == name and effect.on_self is on_self


def test_cryo_burst_freezes():
    assert isinstance(element_effect("Cryo", 20, burst=True).effect, Stun)


def test_effects_survive_serialization():
    for effect in (StatModifier("Shock", 2, True, stat="armor", percent=-0.3),
                   DamageOverTime("Burn", 2, per_action=6), Stun("Frozen", 1)):
        assert effect_from_dict(effect.to_dict()) == effect


def test_talent_skill_is_magical_and_applies_element():
    caster, target = make(attack=20, vision="Pyro"), make(armor=50)
    talent = TalentAbility.for_type("Searing Onslaught", "", "ELEMENTAL_SKILL", "Pyro")

    message = talent.use(caster, target).message

    assert target.health == 70                      # 20 * 1.5, armor ignored
    assert [e.name for e in target.effects] == ["Burn"]
    assert "[Burn on C]" in message and talent.cooldown == 2


def test_undo_restores_effects():
    game = Game(FakeDisplayer())
    a, b = make("A"), make("B")
    a.learn_ability(Fireball(20))
    game.use_ability(a, "Fireball", b)

    game.undo()

    assert b.health == 100 and b.effects == ()


# -- turn order by speed (5.4) -----------------------------------------------------------


def order(speeds, count):
    chars = [make(f"s{s}", speed=s) for s in speeds]
    timeline = Timeline(DEFAULT_CONFIG, chars, chars)
    return [(c.name, t) for c, t in timeline.upcoming(count)]


def test_speed_200_acts_first_and_twice_per_turn():
    assert order([100, 200], 3) == [("s200", 25.0), ("s100", 50.0), ("s200", 75.0)]


def test_speed_150_acts_before_100():
    assert order([100, 150], 2)[0][0] == "s150"


def test_turn_of_time():
    timeline = Timeline(DEFAULT_CONFIG, [make()], [])
    assert [timeline.turn_of(t) for t in (25, 100, 100.5, 250)] == [1, 1, 2, 3]


def test_slow_debuff_delays_next_action():
    fast, other = make("fast", speed=200), make("other", speed=100)
    timeline = Timeline(DEFAULT_CONFIG, [fast, other], [fast, other])
    timeline.advance(fast)                     # acted at 25 -> next at 75 (interval 50)
    fast.apply_effect(StatModifier("Chill", 2, True, stat="speed", percent=-0.5))
    timeline.advance(fast)                     # acted at 75, slowed to speed 100 -> +100

    assert timeline.state()[0] == pytest.approx(175)


# -- battle loop ------------------------------------------------------------------------


class AttackOnly(EnemyAI):
    def decide(self, actor, allies, foes, config):
        return Decision("attack", next(f for f in foes if f.is_alive))


def battle_of(heroes, enemies, **kw):
    return Battle(Game(FakeDisplayer()), heroes, enemies, AttackOnly(), rng=NoCrit(), **kw)


def test_faster_enemy_acts_before_the_first_hero():
    battle = battle_of([make("Hero", speed=100)], [make("Wolf", speed=200, attack=10)])

    battle.start()

    assert battle.heroes[0].health == 90
    assert battle.current_hero.name == "Hero"
    assert [r.actor for r in battle.history[0].records] == ["Wolf"]


def test_history_records_every_action_with_breakdown():
    battle = battle_of([make("Hero", attack=30)], [make("Orc", hp=200, armor=10)])
    battle.attack(battle.enemies[0])

    first = battle.history[0].records[0]
    assert (first.actor, first.action, first.target, first.amount) == ("Hero", "attack", "Orc", 20)
    assert first.detail == "30 physical -10 armor = 20"
    assert first.target_side == "enemy"


def test_cooldown_blocks_ability_until_it_recovers():
    hero = make("Hero", attack=20)
    hero.learn_ability(PowerStrike(5))          # cooldown 1
    battle = battle_of([hero], [make("Dummy", hp=1000, attack=1)])

    battle.use_ability("Power Strike", battle.enemies[0])
    with pytest.raises(ValueError, match="cooldown"):
        battle.use_ability("Power Strike", battle.enemies[0])
    battle.attack(battle.enemies[0])
    battle.use_ability("Power Strike", battle.enemies[0])   # ready again


def test_stun_skips_the_action():
    hero = make("Hero", attack=5)
    battle = battle_of([hero], [make("Orc", hp=500, attack=10)])
    battle.start()
    battle.enemies[0].apply_effect(Stun("Frozen", 1))

    battle.attack(battle.enemies[0])

    assert battle.heroes[0].health == 100           # the orc lost its action
    assert any(r.action == "stun" for r in battle.history[0].records)


def test_dot_can_finish_the_battle():
    battle = battle_of([make("Hero", attack=1)], [make("Orc", hp=5, attack=1)])
    battle.enemies[0].apply_effect(DamageOverTime("Burn", 3, per_action=10))

    battle.defend()

    assert battle.outcome.value == "victory"
    assert battle.result().damage_dealt == 5


def test_heal_has_a_cooldown():
    battle = battle_of([make("Cleric", attack=20)], [make("Orc", attack=30, hp=999)])
    battle.attack(battle.enemies[0])
    battle.heal(None)
    battle.attack(battle.enemies[0])

    with pytest.raises(ValueError, match="cooldown"):
        battle.heal(None)


def test_saved_battle_continues_identically(tmp_path):
    def setup():
        hero = make("Hero", attack=25, vision="Pyro", speed=120)
        hero.learn_ability(TalentAbility.for_type("Blaze", "", "ELEMENTAL_SKILL", "Pyro"))
        return battle_of([hero, make("Squire", speed=90)], [make("Orc", hp=300, armor=5, attack=12)])

    battle = setup()
    battle.use_ability("Blaze", battle.enemies[0])
    path = str(tmp_path / "battle.json")
    BattleRepository().save(path, battle)

    loaded = BattleRepository().load(path, Game(FakeDisplayer()), AttackOnly(), NoCrit())

    assert loaded.current_hero.name == battle.current_hero.name
    assert loaded.enemies[0].health == battle.enemies[0].health
    assert [e.name for e in loaded.enemies[0].effects] == ["Burn"]
    assert loaded.heroes[0].cooldown_of("Blaze") == battle.heroes[0].cooldown_of("Blaze")
    assert [len(t.records) for t in loaded.history] == [len(t.records) for t in battle.history]
    loaded.attack(loaded.enemies[0])
    battle.attack(battle.enemies[0])
    assert loaded.enemies[0].health == battle.enemies[0].health


def test_old_battle_save_format_is_rejected(tmp_path):
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"round": 1, "catalog": {}}))

    with pytest.raises(ValueError, match="unsupported"):
        BattleRepository().load(str(path), Game(FakeDisplayer()))


# -- config ---------------------------------------------------------------------------------


def test_config_repository_round_trip_and_validation(tmp_path):
    path = str(tmp_path / "game.json")
    ConfigRepository().save(path, GameConfig(defend_multiplier=0.4))

    assert ConfigRepository().load(path).defend_multiplier == 0.4
    (tmp_path / "bad.json").write_text('{"defend_multipler": 0.4}')
    with pytest.raises(ValueError, match="Unknown"):
        ConfigRepository().load(str(tmp_path / "bad.json"))
    with pytest.raises(ValueError):
        GameConfig(max_resist=1.5)


def test_shipped_config_matches_defaults():
    assert ConfigRepository().load("config/game.json") == DEFAULT_CONFIG


# -- profiles: API JSON and custom files -----------------------------------------------------


def test_api_json_is_parsed_into_profile(genshin_service):
    profile = genshin_service.profile("albedo")

    assert profile.source == "api" and profile.element == "Geo"
    assert profile.affiliation == "Knights of Favonius" and profile.birthday == "09-13"
    assert [t.type for t in profile.talents] == ["NORMAL_ATTACK", "ELEMENTAL_SKILL", "ELEMENTAL_BURST"]
    assert len(profile.passives) == 3 and profile.constellations[0].startswith("C1 ")
    assert profile.image.endswith("/albedo/card")
    assert 0.1 <= profile.resist <= 0.2 and 90 <= profile.speed <= 115


def test_api_character_talents_carry_element(genshin_service):
    albedo = genshin_service.create_character("albedo")

    skill = albedo.get_ability("Abiogenesis: Solar Isotoma")
    assert skill.element == "Geo" and skill.damage_type is DamageType.MAGICAL


def test_profile_validation():
    with pytest.raises(ValueError, match="health"):
        CharacterProfile("X", health=0, damage=5)
    with pytest.raises(ValueError, match="element"):
        CharacterProfile("X", health=10, damage=5, element="Lava")


def test_custom_profiles_file(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps([
        {"name": "Kael", "health": 110, "damage": 24, "speed": 160, "element": "Pyro",
         "talents": [{"name": "Cinder Dash", "type": "ELEMENTAL_SKILL"}],
         "abilities": [{"kind": "power_strike", "bonus_damage": 12}]},
        {"name": "Broken", "health": -1, "damage": 1},
        {"name": "Typo", "health": 5, "damage": 1, "spead": 3},
    ]))

    report = ProfileRepository().load(str(path))
    kael = ProfileBuilder().build(report.profiles[0])

    assert [p.name for p in report.profiles] == ["Kael"]
    assert len(report.errors) == 2 and "#3" in report.errors[1] and "spead" in report.errors[1]
    assert kael.speed == 160 and kael.abilities == ("Cinder Dash", "Power Strike")
    assert kael.get_ability("Power Strike").bonus_damage == 12


def test_sample_profiles_load_without_errors():
    report = ProfileRepository().load("samples/profiles/heroes.json")

    assert not report.errors and len(report.profiles) == 4


def test_character_card_view_model(genshin_service):
    card = CharacterCardFactory().from_profile(genshin_service.profile("diluc"))

    assert card.stars == "★★★★★" and card.element_color == "#EF7A35"
    assert card.subtitle == "The Dark Side of Dawn · Pyro · Claymore"
    assert ("Burst", "Dawn") in card.talents
    hp = card.stats[0]
    assert hp.label == "HP" and hp.ratio == 1.0
    assert card.image_url.endswith("/diluc/card")


# -- cli -------------------------------------------------------------------------------------


def test_cli_import_and_battle_history(chars):
    out = chars.run("import samples/profiles/heroes.json")
    assert "Imported: Ragnar [c1], Elowen [c2], Kael [c3], Grimtooth [c4]" in out
    assert "Skipped" in chars.run("import samples/profiles/heroes.json")

    chars.run("game start --team c3 --enemies c4")
    chars.run("attack")
    history = chars.run("history")

    assert "Turn 1" in history and "physical" in history
    chars.run("flee --yes")
    assert "Kael" in chars.run("game log")


def test_cli_card_and_config(chars):
    chars.run("db create diluc")

    assert "Dawn — Burst" in chars.run("card c1")
    assert "defend_multiplier" in chars.run("game config")
    assert "Constellation" in chars.run("db card diluc")
