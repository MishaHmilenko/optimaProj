"""Game strategies.

GameStrategy (main mode): pick characters, start / resume a battle,
show saved results.

BattleStrategy (battle mode): the main game loop. `game start` pushes a
"battle" Mode onto the CLI, so while fighting the prompt changes and
only battle actions (plus help/back/exit) are available. When the
battle ends, its result is stored and the mode is popped.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Iterable

from core.game import Battle, Character, EnemyAI, Game

from ..framework import CLI, Args, Command, CommandError, CommandGroup, ICommandStrategy, Mode, UsageError
from ..state import CharactersContext


# -- battle mode -----------------------------------------------------------------------


class BattleSession:
    """Links one Battle to the CLI: after every action shows the state,
    and when the battle is over saves the result and leaves the mode."""

    def __init__(self, ctx: CharactersContext, battle: Battle) -> None:
        self.ctx = ctx
        self.battle = battle

    def after_action(self, cli: CLI) -> None:
        if self.battle.is_over:
            self.finish(cli)
            return
        hero = self.battle.current_hero
        enemies = ", ".join(f"{i}) {e.name} {e.health}/{e.max_health}"
                            for i, e in enumerate(self.battle.enemies, 1) if e.is_alive)
        effects = ", ".join(e.describe() for e in hero.effects)
        cli.info(f"Turn {self.battle.turn} · {hero.name}'s action "
                 f"(HP {hero.health}/{hero.max_health}{'; ' + effects if effects else ''}) · enemies: {enemies}")

    def finish(self, cli: CLI) -> None:
        self.ctx.active_battle = None
        result = self.battle.result()
        cli.display(result)
        self.ctx.results.append(result)
        cli.success(f"Result saved to {self.ctx.results.path}")
        cli.pop_mode()

    def close(self) -> None:
        if self.ctx.active_battle is self.battle:
            self.ctx.active_battle = None
        self.battle.close()


class _BattleCommand(Command):
    #: False for commands that do not use up the hero's turn
    takes_turn = True

    def __init__(self, session: BattleSession) -> None:
        self._session = session

    @property
    def battle(self) -> Battle:
        return self._session.battle

    def _enemy(self, ref: str | None) -> Character | None:
        if ref is None:
            return next((e for e in self.battle.enemies if e.is_alive), None)
        target = self.battle.find(ref, self.battle.enemies)
        if target is None:
            raise CommandError(f"No enemy '{ref}'. Use its number from 'status'.")
        return target

    def run(self, args: Args, cli: CLI) -> None:
        super().run(args, cli)
        if self.takes_turn:
            self._session.after_action(cli)


class StatusCommand(_BattleCommand):
    name = "status"
    description = "show both teams, whose turn it is and the abilities"
    aliases = ("st",)
    takes_turn = False

    def execute(self, args: Args, cli: CLI) -> None:
        cli.display(self.battle)


class AttackCommand(_BattleCommand):
    name = "attack"
    usage = "[enemy#]"
    description = "basic attack (default target: first enemy standing)"
    aliases = ("a",)

    def execute(self, args: Args, cli: CLI) -> None:
        self.battle.attack(self._enemy(args.arg(0)))


class SkillCommand(_BattleCommand):
    name = "skill"
    usage = "<ability#|name> [enemy#]"
    description = "use one of the current hero's abilities"
    aliases = ("s",)
    min_args = 1

    def execute(self, args: Args, cli: CLI) -> None:
        hero = self.battle.current_hero
        ref = args.positional[0]
        if ref.isdigit():
            index = int(ref) - 1
            if not 0 <= index < len(hero.abilities):
                count = len(hero.abilities)
                raise CommandError(f"{hero.name} knows {count} abilit{'y' if count == 1 else 'ies'}: "
                                   f"use a number from 1 to {count}.")
            ref = hero.abilities[index]
        self.battle.use_ability(ref, self._enemy(args.arg(1)))


class HealCommand(_BattleCommand):
    name = "heal"
    usage = "[ally#]"
    description = "heal yourself or an ally (amount depends on attack)"
    aliases = ("h",)

    def execute(self, args: Args, cli: CLI) -> None:
        ref = args.arg(0)
        ally = None if ref is None else self.battle.find(ref, self.battle.heroes)
        if ref is not None and ally is None:
            raise CommandError(f"No ally '{ref}'.")
        self.battle.heal(ally)


class DefendCommand(_BattleCommand):
    name = "defend"
    description = "halve incoming damage until your next turn"
    aliases = ("d",)

    def execute(self, args: Args, cli: CLI) -> None:
        self.battle.defend()


class HistoryCommand(_BattleCommand):
    name = "history"
    usage = "[--last n | --turn n]"
    description = "turn-by-turn log of the battle (damage breakdown included)"
    aliases = ("log",)
    takes_turn = False

    def execute(self, args: Args, cli: CLI) -> None:
        show_history(cli, self.battle, args)


class FleeCommand(_BattleCommand):
    name = "flee"
    description = "run away (the battle counts as fled)"

    def execute(self, args: Args, cli: CLI) -> None:
        if not args.has("yes", "y") and not cli.dialog.confirm("Flee from the battle?"):
            raise CommandError("You stay and fight.")
        self.battle.flee()


class BattleSaveCommand(_BattleCommand):
    name = "save"
    usage = "[slot | path.json]"
    description = "save the game with this battle (continue later: 'continue' / 'game resume')"
    takes_turn = False

    def execute(self, args: Args, cli: CLI) -> None:
        ctx = self._session.ctx
        info = ctx.save_game(args.arg(0, ctx.default_slot))
        ctx.catalog.dirty = False
        cli.success(f"Battle saved to slot '{info.slot}' ({info.path}) — {info.battle}")


class BattleStrategy(ICommandStrategy):
    name = "battle"
    title = "Battle actions"

    def __init__(self, session: BattleSession) -> None:
        self._commands = [cls(session) for cls in (StatusCommand, AttackCommand, SkillCommand, HealCommand,
                                                   DefendCommand, HistoryCommand, FleeCommand,
                                                   BattleSaveCommand)]

    def commands(self) -> Iterable[Command]:
        return self._commands


def show_history(cli: CLI, battle: Battle, args: Args) -> None:
    turns = battle.history
    if args.has("turn"):
        number = args.int_option("turn", default=0)
        turns = [t for t in turns if t.number == number]
        if not turns:
            raise CommandError(f"No turn {number} yet.")
    else:
        turns = turns[-args.int_option("last", default=len(turns) or 1):]
    if not turns:
        cli.info("Nothing has happened yet.")
    for turn in turns:
        cli.display(turn)


def enter_battle(cli: CLI, ctx: CharactersContext, battle: Battle, resumed: bool = False) -> None:
    session = BattleSession(ctx, battle)
    ctx.last_battle = battle
    ctx.active_battle = battle
    cli.push_mode(Mode("battle", "battle> ", [BattleStrategy(session)], on_leave=session.close))
    cli.success("The battle continues!" if resumed else
                "The battle begins! Type 'help' for actions, 'status' to look around.")
    battle.start()  # faster enemies may act before the first hero
    if battle.is_over:
        session.finish(cli)
        return
    cli.display(battle)


# -- main mode: game ---------------------------------------------------------------------


class _GameCommand(Command):
    def __init__(self, ctx: CharactersContext, rng: random.Random) -> None:
        self._ctx = ctx
        self._rng = rng

    def _roster(self) -> list[tuple[str, Character]]:
        return [(k, c) for k, c in self._ctx.catalog.unique_entries(self._ctx.catalog.characters) if c.is_alive]


class RosterCommand(_GameCommand):
    name = "roster"
    description = "characters available for a game"

    def execute(self, args: Args, cli: CLI) -> None:
        roster = self._roster()
        cli.table(["ID", "Name", "HP", "ATK", "ARM", "RES", "SPD", "Element", "Abilities"],
                  [[k, c.name, c.max_health, c.attack_power, c.armor, f"{c.resist:.0%}", c.speed,
                    c.data.vision, len(c.abilities)] for k, c in roster])
        if not roster:
            cli.info("No characters yet: 'create char' or 'db create <slug>'.")


class StartCommand(_GameCommand):
    name = "start"
    usage = "[--team c1,c2] [--enemies c3|random] [--count n]"
    description = "choose a team and enemies, then start the battle"

    def execute(self, args: Args, cli: CLI) -> None:
        if cli.mode.name == "battle":
            raise CommandError("A battle is already running.")
        roster = self._roster()
        if not roster:
            raise CommandError("No characters to play with: 'create char' or 'db create <slug>' first.")
        team_ids = args.list_option("team")
        if not team_ids:
            RosterCommand(self._ctx, self._rng).execute(args, cli)
            team_ids = self._ask_ids(cli, "Your team (ids, comma separated)")
        team = [self._ctx.catalog.require_character(key) for key in team_ids]

        enemy_ids = args.list_option("enemies", "e")
        if not enemy_ids:
            enemy_ids = self._ask_ids(cli, "Enemies (ids, or 'random')", default="random")
        enemies = (self._random_enemies(cli, args.int_option("count", default=len(team)))
                   if enemy_ids == ["random"]
                   else [self._ctx.catalog.require_character(key) for key in enemy_ids])

        if set(map(id, team)) & set(map(id, enemies)):
            raise CommandError("A character cannot fight on both sides.")
        battle = Battle(Game(cli.as_displayer()), team, enemies, EnemyAI(self._rng),
                        config=self._ctx.config, rng=self._rng)
        enter_battle(cli, self._ctx, battle)

    def _ask_ids(self, cli: CLI, prompt: str, default: str | None = None) -> list[str]:
        raw = cli.dialog.ask(prompt, default)
        return [part.strip() for part in raw.split(",") if part.strip()]

    def _random_enemies(self, cli: CLI, count: int) -> list[Character]:
        service = self._ctx.service
        if service is None:
            pool = [c for _, c in self._roster()]
            return [self._rng.choice(pool) for _ in range(max(1, count))]
        slugs = service.list_characters()
        enemies = [service.create_character(self._rng.choice(slugs)) for _ in range(max(1, count))]
        cli.info("Enemies from the database: " + ", ".join(e.name for e in enemies))
        return enemies


def resume_battle(ctx: CharactersContext, rng: random.Random | None):
    """Builds the battle from a saved payload and enters battle mode."""
    rng = rng or random.Random()

    def resume(cli: CLI, payload: dict, source: str) -> None:
        battle = ctx.saves.battles.from_dict(payload, Game(cli.as_displayer()), EnemyAI(rng), rng, source)
        enter_battle(cli, ctx, battle, resumed=True)

    return resume


class ResumeCommand(_GameCommand):
    name = "resume"
    usage = "[slot | path.json]"
    description = "continue a saved battle (default: the newest save that has one)"

    def execute(self, args: Args, cli: CLI) -> None:
        if cli.mode.name == "battle":
            raise CommandError("A battle is already running.")
        target = args.arg(0)
        if target is None:
            latest = self._ctx.saves.latest(with_battle=True)
            if latest is None:
                raise CommandError("No saved battle. Use 'save' during a battle.")
            target = str(latest.path)
        try:
            loaded = self._ctx.saves.load(target)
        except FileNotFoundError:
            raise CommandError(f"No such file or save slot: {target}") from None
        if not loaded.battle:
            raise CommandError(f"Save '{loaded.info.slot}' has no unfinished battle.")
        cli.info(f"Resuming {loaded.info.battle} from '{loaded.info.slot}' (saved {loaded.info.when}).")
        resume_battle(self._ctx, self._rng)(cli, loaded.battle, str(loaded.info.path))


class ResultsCommand(_GameCommand):
    name = "results"
    usage = "[--last n]"
    description = "history of finished battles"

    def execute(self, args: Args, cli: CLI) -> None:
        results = self._ctx.results.all()
        last = args.int_option("last", default=10)
        if last < 1:
            raise UsageError("--last must be positive")
        shown = results[-last:]
        cli.table(["#", "When", "Outcome", "Rounds", "Team", "Enemies", "Dealt", "Taken"],
                  [[len(results) - len(shown) + i, r.finished_at.replace("T", " "), r.outcome, r.rounds,
                    ", ".join(r.heroes), ", ".join(r.enemies), r.damage_dealt, r.damage_taken]
                   for i, r in enumerate(shown, 1)])
        wins = sum(r.outcome == "victory" for r in results)
        cli.info(f"{len(results)} battle(s), {wins} victor{'y' if wins == 1 else 'ies'}.")


class LogCommand(_GameCommand):
    name = "log"
    usage = "[--last n | --turn n]"
    description = "turn history of the last battle"

    def execute(self, args: Args, cli: CLI) -> None:
        if self._ctx.last_battle is None:
            raise CommandError("No battle has been played in this session.")
        show_history(cli, self._ctx.last_battle, args)


class ConfigCommand(_GameCommand):
    name = "config"
    description = "game rules in use (loaded from --config or defaults)"

    def execute(self, args: Args, cli: CLI) -> None:
        cfg = self._ctx.config
        cli.display(cli.style(f"Game config ({self._ctx.config_path or 'defaults'})", "bold", "cyan"))
        cli.table(["Setting", "Value"], [[k, v] for k, v in cfg.to_dict().items()], max_width=80)


class GameStrategy(ICommandStrategy):
    name = "game"
    title = "Text game"

    def __init__(self, ctx: CharactersContext, rng: random.Random | None = None) -> None:
        rng = rng or random.Random()
        sub = [cls(ctx, rng) for cls in (RosterCommand, StartCommand, ResumeCommand, ResultsCommand,
                                         LogCommand, ConfigCommand)]
        self._commands = [CommandGroup("game", "turn-based battle with your characters", sub)]

    def commands(self) -> Iterable[Command]:
        return self._commands
