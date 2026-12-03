"""Autosave - an Observer of the CLI (cli.on_command).

After every successful command it builds the save payload and writes it
to the `autosave` slot, but only if the game state really changed since
the last write (compared by a hash that ignores the timestamp). So
`ls` or `help` cost nothing, while creating a character, equipping an
item or any battle action is on disk right away - closing the terminal
never loses more than the current command.

The baseline is the state at start-up: an untouched new session does
not overwrite the previous autosave.
"""

from __future__ import annotations

import hashlib
import json

from data import AUTOSAVE_SLOT

from .state import CharactersContext


class Autosaver:
    def __init__(self, ctx: CharactersContext, slot: str = AUTOSAVE_SLOT) -> None:
        self._ctx = ctx
        self._slot = slot
        self._last = self._digest(self._payload())
        self.writes = 0

    def _payload(self) -> dict:
        return self._ctx.saves.build(battle=self._ctx.active_battle, slot=self._slot, kind="auto",
                                     **self._ctx.catalog_entries())

    @staticmethod
    def _digest(payload: dict) -> str:
        state = {"catalog": payload["catalog"], "battle": payload["battle"]}
        return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()

    def __call__(self, cli=None, args=None) -> bool:
        payload = self._payload()
        digest = self._digest(payload)
        if digest == self._last:
            return False
        self._ctx.saves.write(self._ctx.saves.resolve(self._slot), payload)
        self._last = digest
        self.writes += 1
        return True
