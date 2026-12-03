"""Battle: the turn-based main loop of the text game (business logic,
independent of any UI).

    Battle(game, heroes, enemies, config=GameConfig, rng=...)
    battle.start()            run automatic actions until a hero must act
    battle.attack / use_ability / heal / defend / flee
    battle.history            list[Turn] with every ActionRecord
    battle.result()           BattleResult for the results table

The order of actions comes from the speed Timeline (turns.py). For every
action slot:

    1. the defend stance of the actor ends
    2. status effects act (damage/heal over time, stun)
    3. a hero waits for the player's command; an enemy asks EnemyAI
    4. the action is executed through Game (Command pattern, observers)
    5. cooldowns and the actor's effects lose one point, the used
       ability starts its cooldown, the timeline advances

Heroes and enemies are clones of the catalog characters, so a battle
never damages the user's catalog. Rules use one GameConfig.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from infra.rendering import IRenderable, IRenderer

from .abilities import Ability
from .character import Character
from .combat import CombatRules
from .commands import AttackCommand, GameCommand, HealCommand, UseAbilityCommand
from .config import DEFAULT_CONFIG, GameConfig
from .game import Game
from .turns import ActionRecord, Timeline, Turn

HEAL = "heal"  # cooldown key of the basic heal
HEAL_COOLDOWN = 2
DAMAGE_ACTIONS = ("attack", "skill", "effect")


class Outcome(str, Enum):
    IN_PROGRESS = "in progress"
    VICTORY = "victory"
    DEFEAT = "defeat"
    FLED = "fled"


@dataclass
class BattleResult(IRenderable):
    outcome: str
    rounds: int                      # number of turns played
    heroes: list[str]
    enemies: list[str]
    survivors: list[str]
    damage_dealt: int
    damage_taken: int
    finished_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def render(self, renderer: IRenderer) -> None:
        renderer.title(f"Battle result: {self.outcome.upper()}")
        renderer.field("Turns", self.rounds)
        renderer.field("Team", ", ".join(self.heroes))
        renderer.field("Enemies", ", ".join(self.enemies))
        renderer.field("Survivors", ", ".join(self.survivors) or "-")
        renderer.field("Damage dealt", self.damage_dealt)
        renderer.field("Damage taken", self.damage_taken)
        renderer.field("Finished", self.finished_at)


# -- enemy AI (Strategy) ----------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    action: str                      # "attack" | "skill" | "heal" | "defend"
    target: Character | None = None
    ability: str = ""


class EnemyAI:
    """Default enemy behaviour:
    * below 35% HP with a ready self-heal -> heal;
    * otherwise, with chance ai_ability_chance, the strongest ready
      damaging ability on the weakest hero;
    * otherwise a basic attack on the weakest hero."""

    def __init__(self, rng: random.Random | None = None, ability_chance: float | None = None) -> None:
        self._rng = rng or random.Random()
        self._chance = ability_chance

    def decide(self, actor: Character, allies: list[Character], foes: list[Character],
               config: GameConfig) -> Decision:
        targets = [c for c in foes if c.is_alive]
        target = min(targets, key=lambda c: (c.health, c.max_health))
        ready = [actor.abilities_map[n] for n in actor.abilities if actor.cooldown_of(n) == 0]
        healers = [a for a in ready if not a.requires_target]
        if healers and actor.health < actor.max_health * 0.35:
            return Decision("skill", None, healers[0].name)
        chance = config.ai_ability_chance if self._chance is None else self._chance
        attackers = [a for a in ready if a.requires_target]
        if attackers and self._rng.random() < chance:
            best = max(attackers, key=lambda a: (a.cooldown, a.name))
            return Decision("skill", target, best.name)
        return Decision("attack", target)


# -- battle ----------------------------------------------------------------------------------


class Battle(IRenderable):
    def __init__(self, game: Game, heroes: list[Character], enemies: list[Character],
                 ai: EnemyAI | None = None, *, config: GameConfig = DEFAULT_CONFIG,
                 rng: random.Random | None = None, clone: bool = True) -> None:
        if not heroes or not enemies:
            raise ValueError("A battle needs at least one hero and one enemy")
        self.config = config
        self._game = game
        self._rng = rng or random.Random()
        if set(map(id, heroes)) & set(map(id, enemies)):
            raise ValueError("A character cannot fight on both sides")
        self.rules = CombatRules(config, self._rng)
        self.heroes = [hero.clone() if clone else hero for hero in heroes]
        self.enemies = [enemy.clone() if clone else enemy for enemy in enemies]
        for character in self.participants:
            character.rules = self.rules
            if clone:
                character.clear_effects()
                character.reset_defense()
            game.add_character(character)
        self._ai = ai or EnemyAI(self._rng)
        self.timeline = Timeline(config, self.participants, self.heroes)
        self.history: list[Turn] = []
        self._pending: tuple[Character, float] | None = None
        self._fled = False
        self._started = False

    # -- state -------------------------------------------------------------------

    @property
    def participants(self) -> list[Character]:
        return self.heroes + self.enemies

    def side_of(self, character: Character) -> str:
        return "hero" if any(character is h for h in self.heroes) else "enemy"

    @property
    def outcome(self) -> Outcome:
        if self._fled:
            return Outcome.FLED
        if not any(enemy.is_alive for enemy in self.enemies):
            return Outcome.VICTORY
        if not any(hero.is_alive for hero in self.heroes):
            return Outcome.DEFEAT
        return Outcome.IN_PROGRESS

    @property
    def is_over(self) -> bool:
        return self.outcome is not Outcome.IN_PROGRESS

    @property
    def current_hero(self) -> Character | None:
        return None if self.is_over or self._pending is None else self._pending[0]

    @property
    def pending_time(self) -> float | None:
        return None if self._pending is None else self._pending[1]

    def restore(self, timeline: list[float], history: list[Turn], pending: int | None,
                pending_time: float | None) -> None:
        """Used by the Data layer when a saved battle is loaded."""
        self.timeline.restore(timeline)
        self.history = list(history)
        self._started = True
        if pending is not None and pending_time is not None:
            self._pending = (self.participants[pending], pending_time)
        else:
            self._advance()

    @property
    def turn(self) -> int:
        if self._pending is not None:
            return self.timeline.turn_of(self._pending[1])
        return self.history[-1].number if self.history else 1

    @property
    def round(self) -> int:  # name used by the CLI of practical 13
        return self.turn

    def find(self, name_or_index: str, side: list[Character]) -> Character | None:
        if name_or_index.isdigit():
            index = int(name_or_index) - 1
            return side[index] if 0 <= index < len(side) else None
        needle = name_or_index.lower()
        return next((c for c in side if c.name.lower() == needle), None)

    # -- main loop ------------------------------------------------------------------

    def start(self) -> None:
        """Run automatic actions until the first hero has to act."""
        if not self._started:
            self._started = True
            self._advance()

    def _advance(self) -> None:
        self._pending = None
        while not self.is_over:
            nxt = self.timeline.peek()
            if nxt is None:
                return
            actor, time = nxt
            self._ensure_turn(time)
            actor.reset_defense()
            if not self._run_start_effects(actor, time):
                continue
            if self.side_of(actor) == "hero":
                self._pending = (actor, time)
                return
            self._enemy_action(actor, time)

    def _ensure_turn(self, time: float) -> None:
        number = self.timeline.turn_of(time)
        if not self.history or self.history[-1].number < number:
            self.history.append(Turn(number))
            self._game.announce(f"— Turn {number} —")

    def _record(self, time: float, actor: Character, action: str, target: Character | None = None,
                amount: int = 0, detail: str = "", text: str = "") -> None:
        self._ensure_turn(time)
        self.history[-1].add(ActionRecord(
            turn=self.timeline.turn_of(time), time=time, actor=actor.name, side=self.side_of(actor),
            action=action, target=target.name if target else "",
            target_side=self.side_of(target) if target else "", amount=amount, detail=detail, text=text))

    def _run_start_effects(self, actor: Character, time: float) -> bool:
        """Effects at the start of the actor's slot. False = no action."""
        for effect in list(actor.effects):
            before = actor.health
            text = effect.on_action_start(actor)
            if text:
                self._game.announce(text)
                damage = before - actor.health
                if damage > 0:
                    detail = actor.last_damage.describe() if actor.last_damage else effect.name
                    self._record(time, actor, "effect", actor, damage, f"{effect.name}: {detail}", text)
                elif actor.health > before:
                    self._record(time, actor, "regen", actor, actor.health - before, effect.name, text)
            if not actor.is_alive:
                self._game.announce(f"{actor.name} is defeated!")
                self._finish_slot(actor)
                return False
            if effect.skips_action:
                self._record(time, actor, "stun", detail=effect.name, text=text or "")
                self._finish_slot(actor)
                return False
        return True

    def _finish_slot(self, actor: Character) -> None:
        # cooldowns tick *before* the ability used in this slot starts its
        # own: cooldown N = the next N own actions cannot use it
        actor.tick_cooldowns()
        for effect in actor.tick_effects():
            self._game.announce(f"{effect.name} wears off {actor.name}.")
        self.timeline.advance(actor)

    def _execute(self, actor: Character, time: float, action: str, command: GameCommand,
                 target: Character | None) -> None:
        for character in self.participants:
            character.last_damage = None
        self._game.execute(command)
        changes = command.health_changes
        amount = 0
        detail = ""
        if target is not None:
            amount = abs(changes.get(target, 0))
            if target.last_damage is not None:
                detail = target.last_damage.describe()
        self._record(time, actor, action, target, amount, detail, command.message)
        for character in self.participants:
            if character is not actor and changes.get(character, 0) < 0 and not character.is_alive:
                self._game.announce(f"{character.name} is defeated!")
        self._finish_slot(actor)

    def _enemy_action(self, enemy: Character, time: float) -> None:
        decision = self._ai.decide(enemy, self.enemies, self.heroes, self.config)
        try:
            self._perform(enemy, time, decision.action, decision.target, decision.ability)
        except ValueError:
            self._perform(enemy, time, "attack", decision.target or self._first_alive(self.heroes), "")

    @staticmethod
    def _first_alive(side: list[Character]) -> Character:
        return next(c for c in side if c.is_alive)

    def _perform(self, actor: Character, time: float, action: str,
                 target: Character | None, ability_name: str) -> None:
        if action == "attack":
            self._execute(actor, time, "attack", AttackCommand(actor, target), target)
        elif action == "skill":
            ability = self._ready_ability(actor, ability_name)
            recipient = target if ability.requires_target or target is not None else actor
            self._execute(actor, time, "skill", UseAbilityCommand(actor, ability.name, target), recipient)
            actor.start_cooldown(ability.name, ability.cooldown)
        elif action == "heal":
            self._execute(actor, time, "heal",
                          HealCommand(actor, self.rules.heal_amount(actor.attack_power),
                                      target if target is not actor else None), target or actor)
            actor.start_cooldown(HEAL, HEAL_COOLDOWN)
        elif action == "defend":
            actor.defend()
            self._record(time, actor, "defend", text=f"{actor.name} defends.")
            self._game.announce(f"{actor.name} takes a defensive stance (damage x{self.config.defend_multiplier:g}).")
            self._finish_slot(actor)  # the stance ends at the start of the actor's next slot
        else:
            raise ValueError(f"Unknown action '{action}'")

    @staticmethod
    def _ready_ability(actor: Character, name: str) -> Ability:
        match = next((a for a in actor.abilities if a.lower() == name.lower()), None)
        if match is None:
            raise ValueError(f"{actor.name} does not know '{name}'.")
        if actor.cooldown_of(match):
            raise ValueError(f"{match} is on cooldown for {actor.cooldown_of(match)} more action(s).")
        return actor.abilities_map[match]

    # -- hero actions -------------------------------------------------------------------

    def _hero(self) -> tuple[Character, float]:
        if self.is_over:
            raise ValueError(f"The battle is over ({self.outcome.value}).")
        if self._pending is None:
            self.start()
        if self._pending is None:
            raise ValueError("No hero is waiting for a command.")
        return self._pending

    def _alive(self, target: Character | None, side: list[Character], what: str) -> Character:
        if target is None or not any(target is c for c in side):
            raise ValueError(f"Unknown {what}.")
        if not target.is_alive:
            raise ValueError(f"{target.name} is already defeated.")
        return target

    def _hero_does(self, action: str, target: Character | None = None, ability: str = "") -> None:
        hero, time = self._hero()
        self._perform(hero, time, action, target, ability)
        self._advance()

    def attack(self, target: Character | None) -> None:
        self._hero_does("attack", self._alive(target, self.enemies, "enemy"))

    def use_ability(self, ability_name: str, target: Character | None) -> None:
        hero, _ = self._hero()
        ability = self._ready_ability(hero, ability_name)
        if ability.requires_target:
            target = self._alive(target, self.enemies + self.heroes, "target")
        elif target is not None:
            target = self._alive(target, self.heroes, "ally")
        self._hero_does("skill", target, ability.name)

    def heal(self, target: Character | None) -> None:
        hero, _ = self._hero()
        recipient = self._alive(target or hero, self.heroes, "ally")
        if hero.cooldown_of(HEAL):
            raise ValueError(f"Heal is on cooldown for {hero.cooldown_of(HEAL)} more action(s).")
        if recipient.health >= recipient.max_health:
            raise ValueError(f"{recipient.name} is already at full health.")
        self._hero_does("heal", recipient)

    def defend(self) -> None:
        self._hero_does("defend")

    def flee(self) -> None:
        hero, time = self._hero() if self._pending else (None, 0.0)
        self._fled = True
        if hero is not None:
            self._record(time, hero, "flee", text="The team flees.")

    # -- results / view ---------------------------------------------------------------------

    def result(self) -> BattleResult:
        dealt = taken = 0
        for turn in self.history:
            for record in turn.records:
                if record.action not in DAMAGE_ACTIONS or record.amount <= 0:
                    continue
                if record.target_side == "enemy":
                    dealt += record.amount
                else:
                    taken += record.amount
        return BattleResult(
            outcome=self.outcome.value,
            rounds=self.turn,
            heroes=[hero.name for hero in self.heroes],
            enemies=[enemy.name for enemy in self.enemies],
            survivors=[hero.name for hero in self.heroes if hero.is_alive],
            damage_dealt=dealt,
            damage_taken=taken,
        )

    def close(self) -> None:
        """Kept for the CLI: nothing to release any more."""

    def render(self, renderer: IRenderer) -> None:
        current = self.current_hero
        renderer.title(f"Turn {self.turn} — {self.outcome.value}")

        def rows(side: list[Character]) -> list[list[object]]:
            return [
                [i, ("> " if c is current else "  ") + c.name, f"{c.health}/{c.max_health}",
                 c.attack_power, c.armor, f"{c.resist:.0%}", c.speed,
                 ", ".join(e.describe() for e in c.effects) if c.is_alive else "defeated"]
                for i, c in enumerate(side, start=1)
            ]

        headers = ["#", "{}", "HP", "ATK", "ARM", "RES", "SPD", "Effects"]
        renderer.text("Your team:")
        renderer.table([h.format("Hero") for h in headers], rows(self.heroes))
        renderer.text("Enemies:")
        renderer.table([h.format("Enemy") for h in headers], rows(self.enemies))
        queue = [f"{c.name}@{t:g}" for c, t in self.timeline.upcoming(6)]
        renderer.field("Order", " → ".join(queue))
        if current is not None:
            renderer.field("Turn of", current.name)
            renderer.bullet_list(
                [f"{i}) {name}" + (f" (cooldown {current.cooldown_of(name)})" if current.cooldown_of(name) else "")
                 for i, name in enumerate(current.abilities, 1)] or ["(none)"],
                label="Abilities")
