"""Where the application keeps its files.

Following each OS convention instead of littering the working folder:

=========  ==========================================  ==========================================
OS         data (saves, results)                       cache (portraits, API responses)
=========  ==========================================  ==========================================
Windows    %LOCALAPPDATA%\\OptimaProj                   %LOCALAPPDATA%\\OptimaProj\\Cache
macOS      ~/Library/Application Support/OptimaProj    ~/Library/Caches/OptimaProj
Linux      $XDG_DATA_HOME/optimaproj (~/.local/share)  $XDG_CACHE_HOME/optimaproj (~/.cache)
=========  ==========================================  ==========================================

`OPTIMA_HOME` (or `--home DIR`) puts everything under one folder
(`DIR/data`, `DIR/cache`) - handy for portable installs and tests.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

APP_NAME = "OptimaProj"
HOME_ENV = "OPTIMA_HOME"


@dataclass(frozen=True)
class AppPaths:
    data: Path
    cache: Path

    @property
    def saves(self) -> Path:
        return self.data / "saves"

    @property
    def images(self) -> Path:
        return self.cache / "images"

    @property
    def api_cache(self) -> Path:
        return self.cache / "api"

    @classmethod
    def under(cls, home: str | Path) -> "AppPaths":
        home = Path(home).expanduser()
        return cls(home / "data", home / "cache")

    @classmethod
    def default(cls, env: Mapping[str, str] | None = None, platform: str | None = None,
                user_home: Path | None = None) -> "AppPaths":
        env = os.environ if env is None else env
        platform = platform or sys.platform
        home = user_home or Path.home()
        if env.get(HOME_ENV):
            return cls.under(env[HOME_ENV])
        if platform.startswith("win"):
            base = Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / APP_NAME
            return cls(base, base / "Cache")
        if platform == "darwin":
            return cls(home / "Library" / "Application Support" / APP_NAME,
                       home / "Library" / "Caches" / APP_NAME)
        data = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
        cache = Path(env.get("XDG_CACHE_HOME") or home / ".cache")
        return cls(data / APP_NAME.lower(), cache / APP_NAME.lower())
