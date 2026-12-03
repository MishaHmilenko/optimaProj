"""Finds files shipped with the application (offline samples, profiles,
default config) in every way the app can be run:

* from the source checkout          -> <repo>/samples/...
* as a PyInstaller build            -> <bundle>/samples/... (sys._MEIPASS)
* installed with pip / pipx (wheel) -> <prefix>/share/optimaproj/samples/...
"""

from __future__ import annotations

import sys
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent.parent
SHARE_DIR = "share/optimaproj"


def roots() -> list[Path]:
    found = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        found.append(Path(bundle))
    found.append(SOURCE_ROOT)
    for prefix in dict.fromkeys((sys.prefix, sys.base_prefix)):
        found.append(Path(prefix) / SHARE_DIR)
    return found


def resource(*parts: str) -> Path:
    """The first existing <root>/<parts>; the source-tree path otherwise
    (so error messages show a sensible location)."""
    for root in roots():
        candidate = root.joinpath(*parts)
        if candidate.exists():
            return candidate
    return SOURCE_ROOT.joinpath(*parts)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
