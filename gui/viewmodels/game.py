"""GameViewModel - the window works as the game console.

The whole text game already runs on the CLI facade (practical 13). The
GUI does not duplicate it: GuiConsole is one more IConsole, so every
line the game loop prints goes to an output event (bound to a text
field) and every question of a CLI dialog becomes a dialog box of the
View (the `ask` callback).

On top of that the ViewModel exposes what the screen needs:
* the current mode (main / battle) and the matching quick-action buttons;
* save slots (list, save, load, continue, delete) - practical 15;
* command history for the input field (Up / Down).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from cli.framework import IConsole

from ..observable import Event

ANSI = re.compile(r"\x1b\[[0-9;]*m")


class GuiConsole(IConsole):
    """IConsole for a window: write -> event, read -> dialog callback."""

    def __init__(self) -> None:
        self.line_written = Event()      # (text)
        self.line_replaced = Event()     # (text) - progress bars rewrite the last line
        self.ask: Callable[[str], str | None] | None = None
        self._inline = False

    @property
    def interactive(self) -> bool:
        return self.ask is not None

    @property
    def color(self) -> bool:
        return False

    def write(self, text: str = "") -> None:
        self._inline = False
        for line in ANSI.sub("", str(text)).split("\n"):
            self.line_written.emit(line)

    def write_inline(self, text: str) -> None:
        text = ANSI.sub("", text)
        done = text.endswith("\n")
        text = text.rstrip("\n").rstrip()
        (self.line_replaced if self._inline else self.line_written).emit(text)
        self._inline = not done

    def read(self, prompt: str = "") -> str:
        if self.ask is None:
            raise EOFError
        answer = self.ask(ANSI.sub("", prompt).strip())
        if answer is None:
            raise EOFError
        self.line_written.emit(f"{prompt.strip()} {answer}".rstrip())
        return answer


@dataclass(frozen=True)
class QuickAction:
    label: str
    command: str


MAIN_ACTIONS = (
    QuickAction("Мої персонажі", "ls"),
    QuickAction("Команда", "game roster"),
    QuickAction("Почати бій", "game start"),
    QuickAction("Результати", "game results"),
    QuickAction("Допомога", "help"),
)
BATTLE_ACTIONS = (
    QuickAction("Атака", "attack"),
    QuickAction("Захист", "defend"),
    QuickAction("Лікування", "heal"),
    QuickAction("Стан", "status"),
    QuickAction("Історія", "history --last 3"),
    QuickAction("Втекти", "flee"),
)


class GameViewModel:
    def __init__(self, cli, ctx, console: GuiConsole) -> None:
        self.cli = cli
        self.ctx = ctx
        self.console = console
        self.history: list[str] = []
        self._cursor = 0
        self.mode_changed = Event()     # (mode name, prompt)
        self.saves_changed = Event()    # (list[SaveInfo])
        self.catalog_changed = Event()  # ()
        self._last_mode = cli.mode.name

    # -- state ---------------------------------------------------------------------------

    @property
    def mode(self) -> str:
        return self.cli.mode.name

    @property
    def in_battle(self) -> bool:
        return self.mode == "battle"

    @property
    def prompt(self) -> str:
        return self.cli.mode.prompt

    @property
    def actions(self) -> tuple[QuickAction, ...]:
        return BATTLE_ACTIONS if self.in_battle else MAIN_ACTIONS

    def saves(self):
        return self.ctx.saves.list()

    def welcome(self) -> None:
        self.console.write("=== Каталог персонажів і текстова гра ===")
        self.console.write("Вводьте команди внизу (help — список) або користуйтеся кнопками.")
        latest = self.ctx.saves.latest()
        if latest is not None:
            battle = f", бій {latest.battle}" if latest.battle else ""
            self.console.write(f"Останній сейв: '{latest.slot}' {latest.when}, "
                               f"{latest.characters} персонаж(ів){battle}. Натисніть «Продовжити».")
        self.refresh()

    # -- commands ------------------------------------------------------------------------

    def execute(self, line: str) -> bool:
        line = line.strip()
        if not line:
            return True
        if not self.history or self.history[-1] != line:
            self.history.append(line)
        self._cursor = len(self.history)
        self.console.write(f"{self.prompt}{line}")
        if line.split()[0] in ("exit", "quit"):
            self.console.write("Щоб вийти, закрийте вікно (прогрес уже збережено автосейвом).")
            return True
        ok = self.cli.exec_command(line)
        self.refresh()
        return ok

    def refresh(self) -> None:
        if self.mode != self._last_mode:
            self._last_mode = self.mode
        self.mode_changed.emit(self.mode, self.prompt)
        self.saves_changed.emit(self.saves())
        self.catalog_changed.emit()

    def save(self, slot: str) -> bool:
        return self.execute(f"save {slot.strip() or self.ctx.default_slot}")

    def load(self, slot: str) -> bool:
        if self.in_battle:
            self.console.write("Спершу завершіть бій або вийдіть з нього (back).")
            return False
        return self.execute(f"load {slot}")

    def continue_game(self) -> bool:
        if self.in_battle:
            self.console.write("Бій уже триває.")
            return False
        return self.execute("continue")

    def delete(self, slot: str) -> bool:
        if not self.ctx.saves.delete(slot):
            self.console.write(f"Немає сейву '{slot}'.")
            return False
        self.console.write(f"Сейв '{slot}' видалено.")
        self.refresh()
        return True

    # -- input history -------------------------------------------------------------------

    def previous(self) -> str:
        if self.history:
            self._cursor = max(0, self._cursor - 1)
            return self.history[self._cursor]
        return ""

    def next(self) -> str:
        if self._cursor < len(self.history) - 1:
            self._cursor += 1
            return self.history[self._cursor]
        self._cursor = len(self.history)
        return ""
