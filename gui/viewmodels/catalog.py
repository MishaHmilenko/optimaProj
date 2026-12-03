"""CatalogViewModel - the state behind the "Catalog" screen.

Two sources of cards:

* "database" - every character of the remote database: details from the
  API (GenshinService, cached) and the portrait from the ImageCache
  (downloaded once, then a local file - practical 15);
* "mine"     - the user's own characters (custom and from the API) from
  the shared catalog, with their current stats.

Both become CardItem around a CharacterCard (practical 14), so the View
only binds fields: picture file, name, stars, colours, stat bars, facts.
Loading the database is slow (one request per character), so it is
split into `fetch_database()` (pure, may run in a worker thread) and
`show()` (updates the state on the UI thread).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from services import CharacterCard, CharacterCardFactory

from ..observable import Event

SOURCES = {"database": "База персонажів (API)", "mine": "Мої персонажі"}
SORTS = {"name": "За ім'ям", "rarity": "За рідкісністю", "element": "За стихією"}


@dataclass(frozen=True)
class CardItem:
    key: str              # slug for the database, catalog id (c1) for "mine"
    card: CharacterCard
    image_path: str       # local file or "" (the View draws a placeholder)
    source: str
    in_catalog: bool = False

    @property
    def name(self) -> str:
        return self.card.name

    @property
    def initials(self) -> str:
        return "".join(part[0] for part in self.name.split()[:2]).upper() or "?"

    @property
    def short_info(self) -> str:
        facts = dict(self.card.facts)
        return " · ".join(p for p in (self.card.element, self.card.subtitle.split(" · ")[-1]
                                      if self.card.subtitle else "", facts.get("Nation", "")) if p)

    def matches(self, text: str) -> bool:
        if not text:
            return True
        haystack = " ".join([self.name, self.key, self.card.subtitle, self.card.element,
                             *(value for _, value in self.card.facts)]).lower()
        return all(word in haystack for word in text.lower().split())


@dataclass
class FetchResult:
    items: list[CardItem]
    failed: list[str]


class CatalogViewModel:
    def __init__(self, ctx, run_command: Callable[[str], bool] | None = None,
                 offline_factory: Callable[[], object] | None = None, offline: bool = False) -> None:
        self._ctx = ctx
        self._offline_factory = offline_factory
        self.offline = offline
        self._factory = CharacterCardFactory()
        self._run_command = run_command
        self._items: dict[str, list[CardItem]] = {"database": [], "mine": []}
        self._profiles: dict = {}
        self.source = "database"
        self.filter_text = ""
        self.sort = "name"
        self.busy = False
        self.status = ""
        # events for the View
        self.cards_changed = Event()      # (list[CardItem])
        self.status_changed = Event()     # (str)
        self.busy_changed = Event()       # (bool)
        self.offline_offered = Event()    # (error) - the API failed, samples are available
        self.offline_changed = Event()    # (bool)

    @property
    def _service(self):
        return self._ctx.service

    # -- state ---------------------------------------------------------------------------

    @property
    def visible(self) -> list[CardItem]:
        items = [i for i in self._items[self.source] if i.matches(self.filter_text)]
        key = {
            "name": lambda i: i.name.lower(),
            "rarity": lambda i: (-len(i.card.stars), i.name.lower()),
            "element": lambda i: (i.card.element or "~", i.name.lower()),
        }[self.sort]
        return sorted(items, key=key)

    def _set_status(self, text: str) -> None:
        self.status = text
        self.status_changed.emit(text)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.busy_changed.emit(busy)

    def _publish(self) -> None:
        self.cards_changed.emit(self.visible)

    def set_filter(self, text: str) -> None:
        self.filter_text = text.strip()
        self._publish()

    def set_sort(self, sort: str) -> None:
        if sort not in SORTS:
            raise ValueError(sort)
        self.sort = sort
        self._publish()

    def set_source(self, source: str) -> None:
        if source not in SOURCES:
            raise ValueError(source)
        self.source = source
        if source == "mine":
            self.reload_mine()
        else:
            self._publish()
            self._set_status(self._summary())

    # -- database ------------------------------------------------------------------------

    def begin_load(self) -> None:
        self._set_busy(True)
        self._set_status("Завантаження бази персонажів…")

    def fetch_database(self, progress: Callable[[int, int, str], None] | None = None) -> FetchResult:
        """Slow part: API details + portraits. Touches no UI state, so the
        View may run it in a worker thread."""
        slugs = self._service.list_characters()
        items, failed = [], []
        for index, slug in enumerate(slugs, start=1):
            if progress:
                progress(index, len(slugs), slug)
            try:
                if slug not in self._profiles:
                    self._profiles[slug] = self._service.profile(slug)
                profile = self._profiles[slug]
            except Exception:  # one broken entry must not hide the others
                failed.append(slug)
                continue
            image = ""
            try:
                image = str(self._service.portrait(slug, "icon-big").path)
            except Exception:
                pass  # the card is drawn with a placeholder
            items.append(CardItem(slug, self._factory.from_profile(profile, image), image, "database"))
        return FetchResult(items, failed)

    def show(self, result: FetchResult) -> None:
        self._items["database"] = result.items
        self._set_busy(False)
        if self.source == "database":
            self._publish()
        status = self._summary()
        if result.failed:
            status += f" Не вдалося завантажити: {', '.join(result.failed)}."
        self._set_status(status)

    def fail(self, error: Exception) -> None:
        self._set_busy(False)
        if self.can_go_offline:
            self._set_status(f"Помилка: {error}. Можна перейти в офлайн-режим зі зразками.")
            self.offline_offered.emit(error)
        else:
            self._set_status(f"Помилка: {error}.")

    @property
    def can_go_offline(self) -> bool:
        return not self.offline and self._offline_factory is not None

    def go_offline(self) -> None:
        """Switch the whole app (catalog and game commands) to the bundled
        samples - the API is down, but the program stays usable."""
        if not self.can_go_offline:
            return
        self._ctx.service = self._offline_factory()
        self._ctx.api_cache = None
        self._profiles.clear()
        self.offline = True
        self.offline_changed.emit(True)
        self._set_status("Офлайн-режим: вбудовані зразки персонажів.")

    def load_database(self) -> None:
        """Synchronous variant (tests, scripts)."""
        self.begin_load()
        try:
            result = self.fetch_database()
        except Exception as exc:
            self.fail(exc)
            return
        self.show(result)

    def _summary(self) -> str:
        items = self._items[self.source]
        with_pictures = sum(bool(i.image_path) for i in items)
        return f"{len(items)} персонаж(ів), з портретом: {with_pictures}."

    # -- my characters -------------------------------------------------------------------

    def reload_mine(self) -> None:
        catalog = self._ctx.catalog
        items = []
        for key, character in catalog.unique_entries(catalog.characters):
            local = self._service.local_portrait(character.data.slug) if self._service else None
            image = str(local.path) if local else ""
            items.append(CardItem(key, self._factory.from_character(character, image), image, "mine", True))
        self._items["mine"] = items
        if self.source == "mine":
            self._publish()
            self._set_status(self._summary())

    # -- commands ------------------------------------------------------------------------

    def add_to_catalog(self, item: CardItem) -> bool:
        """'db create <slug>' through the CLI, so the console shows it and
        the autosave records it."""
        if item.source != "database" or self._run_command is None:
            return False
        ok = self._run_command(f"db create {item.key}")
        self.reload_mine()
        return ok

    def details(self, item: CardItem) -> list[tuple[str, str]]:
        """Label/value rows for the details panel."""
        card = item.card
        rows = [("Ім'я", card.name), ("", card.subtitle), ("Рідкісність", card.stars)]
        rows += [(bar.label, bar.text) for bar in card.stats]
        rows += list(card.facts)
        rows += [(label, name) for label, name in card.talents]
        return [(k, v) for k, v in rows if v]
