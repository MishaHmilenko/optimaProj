"""Safe file writes shared by every persistence class.

* atomic_write_* - write to a temp file in the same folder, fsync, then
  os.replace() it over the target. A crash or a full disk in the middle
  of saving can never leave a half-written save: the old file stays.
* the previous version is kept as `<name>.bak`; read_json() falls back
  to it if the main file is unreadable (and says so).
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_bytes(path: str | Path, data: bytes, *, backup: bool = False) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if backup and path.is_file():
        shutil.copy2(path, backup_path(path))
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def atomic_write_text(path: str | Path, text: str, *, backup: bool = False) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), backup=backup)


def write_json(path: str | Path, payload: Any, *, backup: bool = False) -> None:
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2), backup=backup)


def backup_path(path: str | Path) -> Path:
    path = Path(path)
    return path.with_name(path.name + ".bak")


class CorruptFileError(ValueError):
    """Neither the file nor its backup could be read as JSON."""


def read_json(path: str | Path) -> tuple[Any, bool]:
    """Returns (payload, restored_from_backup)."""
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8")), False
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        bak = backup_path(path)
        if bak.is_file():
            try:
                return json.loads(bak.read_text(encoding="utf-8")), True
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                pass
        if isinstance(error, FileNotFoundError):
            raise
        raise CorruptFileError(f"{path}: file is damaged and has no usable backup") from error
