"""HTTP transport abstraction.

Everything above this module (GenshinApiClient, services, CLI) depends
only on IHttpClient. The real network implementation uses urllib from
the standard library; FileHttpClient serves the same URLs from local
JSON files, which is what the tests and the --offline mode use.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from .fs import write_json


class RemoteServiceError(Exception):
    """Any failure talking to a remote service: network, HTTP status,
    or a response that isn't the JSON we expected."""


class IHttpClient(ABC):
    @abstractmethod
    def get_json(self, url: str) -> Any:
        """GET the URL and return the decoded JSON body."""
        raise NotImplementedError

    def get_bytes(self, url: str) -> bytes:
        """GET the URL and return the raw body (images). Transports that
        cannot serve binary data keep this default."""
        raise RemoteServiceError(f"{type(self).__name__} cannot download binary data ({url})")


class UrllibHttpClient(IHttpClient):
    """Real network client built on urllib.request."""

    def __init__(self, timeout: float = 10.0, user_agent: str = "oop-course-cli/1.0") -> None:
        self._timeout = timeout
        self._user_agent = user_agent

    def _fetch(self, url: str, accept: str) -> bytes:
        request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": self._user_agent})
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise RemoteServiceError(f"HTTP {exc.code} for {url}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RemoteServiceError(f"Network error for {url}: {exc}") from exc

    def get_bytes(self, url: str) -> bytes:
        return self._fetch(url, "image/*,*/*")

    def get_json(self, url: str) -> Any:
        body = self._fetch(url, "application/json")

        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RemoteServiceError(f"Invalid JSON from {url}") from exc


class FileHttpClient(IHttpClient):
    """Serves URLs from a directory: the URL path `/characters/albedo`
    maps to `<root>/characters/albedo.json`. Used for offline mode and
    as a deterministic transport in tests."""

    IMAGE_EXTENSIONS = (".png", ".webp", ".jpg", ".jpeg", ".gif")

    def __init__(self, root: str) -> None:
        self._root = Path(root)
        #: number of requests served - lets tests prove the cache saves requests
        self.requests = 0

    @staticmethod
    def _path(url: str) -> str:
        return urllib.parse.unquote(urllib.parse.urlparse(url).path).strip("/")

    def get_bytes(self, url: str) -> bytes:
        self.requests += 1
        base = self._root / self._path(url)
        for ext in self.IMAGE_EXTENSIONS:
            candidate = base.with_name(base.name + ext)
            if candidate.is_file():
                return candidate.read_bytes()
        raise RemoteServiceError(f"404 (offline sample not found) for {url}")

    def get_json(self, url: str) -> Any:
        self.requests += 1
        path = self._path(url)
        file_path = self._root / f"{path}.json"
        if not file_path.is_file():
            raise RemoteServiceError(f"404 (offline sample not found) for {url}")
        try:
            return json.loads(file_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RemoteServiceError(f"Invalid JSON in {file_path}") from exc


class CachingHttpClient(IHttpClient):
    """Decorator over any IHttpClient: keeps JSON responses on disk.

    * fresh entry (younger than `ttl` seconds)  -> served from disk, no request
    * stale or missing                          -> request; the answer is stored
    * request failed but a stale copy exists    -> the stale copy is served
      (stale-if-error), so the catalog keeps working while the API is down

    Binary downloads are not cached here - ImageCache does that with
    readable file names."""

    def __init__(self, inner: IHttpClient, root: str | Path, ttl: float = 7 * 24 * 3600,
                 clock: Callable[[], float] = time.time) -> None:
        self._inner = inner
        self._root = Path(root)
        self._ttl = ttl
        self._clock = clock
        self.hits = self.misses = self.stale = 0

    def _file(self, url: str) -> Path:
        return self._root / (hashlib.sha256(url.encode("utf-8")).hexdigest()[:32] + ".json")

    def _read(self, url: str) -> dict | None:
        try:
            entry = json.loads(self._file(url).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return entry if isinstance(entry, dict) and entry.get("url") == url else None

    def get_json(self, url: str) -> Any:
        entry = self._read(url)
        if entry is not None and self._clock() - entry.get("fetched_at", 0) < self._ttl:
            self.hits += 1
            return entry["body"]
        try:
            body = self._inner.get_json(url)
        except RemoteServiceError:
            if entry is None:
                raise
            self.stale += 1
            return entry["body"]
        self.misses += 1
        write_json(self._file(url), {"url": url, "fetched_at": self._clock(), "body": body})
        return body

    def get_bytes(self, url: str) -> bytes:
        return self._inner.get_bytes(url)

    def entries(self) -> int:
        return len(list(self._root.glob("*.json"))) if self._root.is_dir() else 0

    def clear(self) -> int:
        files = list(self._root.glob("*.json")) if self._root.is_dir() else []
        for file in files:
            file.unlink(missing_ok=True)
        return len(files)
