"""Infrastructure strategies: talking to the remote character database
(`db ...`) and persisting the catalog (`save`, `load`)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from core.game import ProfileBuilder
from infra import resource
from services import CharacterCardFactory

from ..framework import CLI, Args, Command, CommandError, CommandGroup, ICommandStrategy, UsageError
from ..state import CharactersContext
from .catalog_info import stars


def _columns(cli: CLI, names: list[str], columns: int = 4) -> None:
    if not names:
        cli.info("(nothing found)")
        return
    width = max(len(n) for n in names) + 2
    for start in range(0, len(names), columns):
        cli.display("  " + "".join(n.ljust(width) for n in names[start:start + columns]).rstrip())
    cli.info(f"{len(names)} total")


class _DbCommand(Command):
    def __init__(self, ctx: CharactersContext) -> None:
        if ctx.service is None:
            raise ValueError("database commands need a GenshinService")
        self._ctx = ctx

    @property
    def _service(self):
        # read on every call: the GUI may switch the context to offline samples
        return self._ctx.service


class DbRefresh(_DbCommand):
    name = "refresh"
    usage = "[--weapons] [--images]"
    description = "drop the cache and download the full character list (with details, optionally portraits)"

    def execute(self, args: Args, cli: CLI) -> None:
        self._service.refresh()
        slugs = self._service.list_characters()
        bar = cli.progress(len(slugs), "characters")
        failed = []
        for slug in slugs:
            try:
                self._service.character_info(slug)
            except Exception:  # one broken entry must not stop the refresh
                failed.append(slug)
            bar.advance(label=slug)
        bar.finish("characters")
        if args.has("weapons"):
            weapons = self._service.list_weapons()
            bar = cli.progress(len(weapons), "weapons")
            for slug in weapons:
                try:
                    self._service.weapon_info(slug)
                except Exception:
                    failed.append(slug)
                bar.advance(label=slug)
            bar.finish("weapons")
        if args.has("images") and self._service.images is not None:
            ok = [s for s in slugs if s not in failed]
            downloaded, cached, bad = download_portraits(cli, self._service, ok, ["icon-big"])
            cli.info(f"Portraits: {downloaded} downloaded, {cached} from cache"
                     + (f", not available: {', '.join(bad)}" if bad else "") + ".")
        cli.success(f"Database refreshed: {len(slugs) - len(failed)} character(s) loaded.")
        if failed:
            cli.warn(f"Could not load: {', '.join(failed)}")


class DbChars(_DbCommand):
    name = "chars"
    usage = "[--filter text]"
    description = "list characters available in the database"

    def execute(self, args: Args, cli: CLI) -> None:
        slugs = self._service.list_characters(args.option("filter", "f"))
        infos = [self._service.cached_character(s) for s in slugs]
        if slugs and all(infos):
            cli.table(["Slug", "Name", "Vision", "Weapon", "Rarity", "Nation"],
                      [[i.slug, i.name, i.vision, i.weapon_type, stars(i.rarity), i.nation] for i in infos])
            cli.info(f"{len(slugs)} total")
        else:
            _columns(cli, slugs)
            if slugs:
                cli.info("Run 'db refresh' to load details for the table view.")


class DbWeapons(_DbCommand):
    name = "weapons"
    usage = "[--filter text]"
    description = "list weapons available in the database"

    def execute(self, args: Args, cli: CLI) -> None:
        slugs = self._service.list_weapons(args.option("filter", "f"))
        infos = [self._service.cached_weapon(s) for s in slugs]
        if slugs and all(infos):
            cli.table(["Slug", "Name", "Type", "Rarity", "Base ATK"],
                      [[i.slug, i.name, i.type, stars(i.rarity), i.base_attack] for i in infos])
        else:
            _columns(cli, slugs)


class DbShow(_DbCommand):
    name = "show"
    usage = "<char|weapon> <slug>"
    description = "details from the database, including links to artwork"
    min_args = 2

    def execute(self, args: Args, cli: CLI) -> None:
        kind, slug = args.positional[:2]
        if kind == "char":
            cli.display(self._service.character_info(slug))
        elif kind == "weapon":
            cli.display(self._service.weapon_info(slug))
        else:
            raise UsageError("first argument must be 'char' or 'weapon'")


class DbCreate(_DbCommand):
    name = "create"
    usage = "<slug>"
    description = "add a character from the database to your catalog"
    min_args = 1

    def execute(self, args: Args, cli: CLI) -> None:
        character = self._service.create_character(args.positional[0])
        key = self._ctx.catalog.add_character(character)
        cli.success(f"Created {character.name} as [{key}] — {character}")


class DbEquip(_DbCommand):
    name = "equip"
    usage = "<char_id> <weapon_slug>"
    description = "give a database weapon to a catalog character"
    min_args = 2

    def execute(self, args: Args, cli: CLI) -> None:
        character = self._ctx.catalog.require_character(args.positional[0])
        weapon = self._service.create_weapon(args.positional[1])
        if not character.can_equip(weapon):
            raise CommandError(f"{character.name} cannot equip {weapon.name}: "
                               f"needs {character.data.weapon_type}, weapon is {weapon.data.item_type}.")
        key = self._ctx.catalog.add_item(weapon)
        character.equip(weapon)
        cli.success(f"{character.name} equips {weapon.name} [{key}] — {character}")


def _size(n: int) -> str:
    return f"{n / 1024:.1f} KB" if n < 1_048_576 else f"{n / 1_048_576:.1f} MB"


class DbImages(_DbCommand):
    name = "images"
    usage = "<slug...> | --all [--kind icon-big|card|gacha-splash|all]"
    description = "download character portraits into the local cache (once; later from disk)"

    def execute(self, args: Args, cli: CLI) -> None:
        if self._service.images is None:
            raise CommandError("Image cache is not configured.")
        kind = args.option("kind", "k", default="icon-big") or "icon-big"
        kinds = list(self._service.IMAGE_KINDS) if kind == "all" else [kind]
        slugs = self._service.list_characters() if args.has("all") else args.positional
        if not slugs:
            raise UsageError("name at least one character slug or use --all")
        downloaded, cached, failed = download_portraits(cli, self._service, slugs, kinds)
        cli.success(f"Portraits: {downloaded} downloaded, {cached} already in cache"
                    + (f", {len(failed)} failed" if failed else "") + f" — {self._service.images.root}")
        if failed:
            cli.warn("Could not download: " + ", ".join(failed))


def download_portraits(cli: CLI, service, slugs: list[str], kinds: list[str]):
    downloaded = cached = 0
    failed: list[str] = []
    verbose = len(slugs) * len(kinds) <= 6
    bar = None if verbose else cli.progress(len(slugs) * len(kinds), "portraits")
    for slug in slugs:
        for kind in kinds:
            try:
                image = service.portrait(slug, kind)
            except Exception as exc:  # one missing picture must not stop the rest
                failed.append(f"{slug}/{kind}")
                if verbose:
                    cli.warn(f"{slug}/{kind}: {exc}")
            else:
                cached += image.from_cache
                downloaded += not image.from_cache
                if verbose:
                    how = "from cache" if image.from_cache else f"downloaded {_size(image.size)}"
                    cli.display(f"  {slug}/{kind}: {how} -> {image.path}")
            if bar is not None:
                bar.advance(label=f"{slug}/{kind}")
    if bar is not None:
        bar.finish("portraits")
    return downloaded, cached, failed


class DbCache(_DbCommand):
    name = "cache"
    usage = "[--clear] [--prune MB]"
    description = "local cache: portraits and API responses (size, hits, location)"

    def execute(self, args: Args, cli: CLI) -> None:
        images = self._service.images
        api = self._ctx.api_cache
        if args.has("clear"):
            removed = images.clear() if images else 0
            removed_api = api.clear() if api else 0
            cli.success(f"Cache cleared: {removed} portrait(s), {removed_api} API response(s).")
            return
        prune = args.option("prune")
        if prune is not None:
            if images is None:
                raise CommandError("Image cache is not configured.")
            try:
                limit = float(prune)
            except ValueError:
                raise UsageError("--prune takes a size in MB") from None
            cli.success(f"Removed {images.prune(int(limit * 1_048_576))} least recently used portrait(s).")
        rows = []
        if images is not None:
            st = images.stats()
            rows.append(["Portraits", st.files, _size(st.bytes), f"{st.hits} / {st.misses}", str(st.root)])
        if api is not None:
            rows.append(["API responses", api.entries(), "-", f"{api.hits} / {api.misses}", ""])
        if not rows:
            cli.info("No cache configured.")
            return
        cli.table(["Cache", "Files", "Size", "Hits / downloads", "Folder"], rows, max_width=70)


class DbCard(_DbCommand):
    name = "card"
    usage = "<slug>"
    description = "presentation card (GUI view model) of a database character"
    min_args = 1

    def execute(self, args: Args, cli: CLI) -> None:
        slug = args.positional[0]
        profile = self._service.profile(slug)
        path = ""
        if self._service.images is not None:
            try:
                path = str(self._service.portrait(slug).path)
            except Exception as exc:  # the card is still useful without a picture
                cli.warn(f"Portrait not available: {exc}")
        cli.display(CharacterCardFactory().from_profile(profile, path))
        cli.info("Combat stats are rolled by rarity; 'db create' rolls them again.")


class DatabaseStrategy(ICommandStrategy):
    name = "database"
    title = "Remote database"

    def __init__(self, ctx: CharactersContext) -> None:
        sub = [cls(ctx) for cls in (DbRefresh, DbChars, DbWeapons, DbShow, DbCard, DbImages, DbCache, DbCreate, DbEquip)]
        self._commands = [CommandGroup("db", "remote character database (genshin.jmp.blue)", sub)]

    def commands(self) -> Iterable[Command]:
        return self._commands


# -- storage -----------------------------------------------------------------------------


class SaveCommand(Command):
    name = "save"
    usage = "[slot | path.json]"
    description = "save characters, items and the running battle (default slot: main)"

    def __init__(self, ctx: CharactersContext) -> None:
        self._ctx = ctx

    def execute(self, args: Args, cli: CLI) -> None:
        info = self._ctx.save_game(args.arg(0, self._ctx.default_slot))
        self._ctx.catalog.dirty = False
        cli.success(f"Game saved to slot '{info.slot}' ({info.path}): {info.characters} character(s)"
                    + (f", battle {info.battle}" if info.battle else ""))


def load_game(cli: CLI, ctx: CharactersContext, target: str):
    try:
        loaded = ctx.saves.load(target)
    except FileNotFoundError:
        raise CommandError(f"No such file or save slot: {target}. See 'saves'.") from None
    ctx.restore_catalog(loaded)
    if loaded.from_backup:
        cli.warn(f"{loaded.info.path} was damaged - restored from its backup copy.")
    cli.success(f"Loaded {len(loaded.characters)} character(s) from {loaded.info.path} "
                f"(saved {loaded.info.when or 'earlier'})")
    return loaded


class LoadCommand(Command):
    name = "load"
    usage = "[slot | path.json]"
    description = "load a save (default: the most recent one); replaces the current catalog"

    def __init__(self, ctx: CharactersContext) -> None:
        self._ctx = ctx

    def execute(self, args: Args, cli: CLI) -> None:
        if cli.mode.name == "battle":
            raise CommandError("Finish or leave the battle first ('back').")
        target = args.arg(0)
        if target is None:
            latest = self._ctx.saves.latest()
            if latest is None:
                raise CommandError("No saves yet. Use 'save' first.")
            target = str(latest.path)
        loaded = load_game(cli, self._ctx, target)
        if loaded.battle:
            cli.info(f"This save has an unfinished battle ({loaded.info.battle}). "
                     f"Type 'game resume {loaded.info.slot}' or 'continue' to fight on.")


class ContinueCommand(Command):
    name = "continue"
    description = "continue from the last save (manual or autosave): catalog and the unfinished battle"

    def __init__(self, ctx: CharactersContext, resume) -> None:
        self._ctx = ctx
        self._resume = resume

    def execute(self, args: Args, cli: CLI) -> None:
        if cli.mode.name == "battle":
            raise CommandError("A battle is already running.")
        latest = self._ctx.saves.latest()
        if latest is None:
            raise CommandError("Nothing to continue: there are no saves yet.")
        cli.info(f"Continuing from '{latest.slot}' ({latest.kind}, saved {latest.when}).")
        loaded = load_game(cli, self._ctx, str(latest.path))
        if loaded.battle:
            self._resume(cli, loaded.battle, str(latest.path))


class SavesCommand(Command):
    name = "saves"
    usage = "[--delete slot]"
    description = "list save slots (newest first) or delete one"

    def __init__(self, ctx: CharactersContext) -> None:
        self._ctx = ctx

    def execute(self, args: Args, cli: CLI) -> None:
        saves = self._ctx.saves
        slot = args.option("delete", "d")
        if slot:
            if not saves.delete(slot):
                raise CommandError(f"No save slot '{slot}'.")
            cli.success(f"Deleted save '{slot}'.")
            return
        infos = saves.list()
        if not infos:
            cli.info(f"No saves in {saves.root}")
            return
        cli.table(["Slot", "Kind", "Saved", "Chars", "Battle"],
                  [[i.slot, i.kind, i.when, i.characters, i.battle or "-"] for i in infos], max_width=60)
        cli.info(f"Folder: {saves.root}. 'continue' loads the newest one.")


class ImportCommand(Command):
    name = "import"
    usage = "<profiles.json>"
    description = "add custom characters from a JSON profile file (see samples/profiles)"
    min_args = 1

    def __init__(self, ctx: CharactersContext) -> None:
        self._ctx = ctx

    def execute(self, args: Args, cli: CLI) -> None:
        path = args.positional[0]
        if not Path(path).is_file() and resource(path).is_file():
            path = str(resource(path))  # bundled samples work from any folder
        if not Path(path).is_file():
            raise CommandError(f"No such file: {path}")
        report = self._ctx.profiles.load(path)
        builder = ProfileBuilder(self._ctx.config)
        catalog = self._ctx.catalog
        added = []
        for profile in report.profiles:
            if catalog.find_character(profile.name) is not None:
                cli.warn(f"Skipped '{profile.name}': a character with this name already exists.")
                continue
            added.append(f"{profile.name} [{catalog.add_character(builder.build(profile))}]")
        for error in report.errors:
            cli.warn(f"Skipped entry {error}")
        if added:
            cli.success("Imported: " + ", ".join(added))
        else:
            cli.info("Nothing imported.")


class StorageStrategy(ICommandStrategy):
    name = "storage"
    title = "Saves"

    def __init__(self, ctx: CharactersContext, rng=None) -> None:
        from .game import resume_battle
        self._commands = [SaveCommand(ctx), LoadCommand(ctx), ContinueCommand(ctx, resume_battle(ctx, rng)),
                          SavesCommand(ctx), ImportCommand(ctx)]

    def commands(self) -> Iterable[Command]:
        return self._commands
