"""ImageCache - portraits downloaded once, then served from local files.

Layout (readable on purpose, a user can open the folder):

    <cache>/images/characters/albedo/icon-big.png
    <cache>/images/characters/albedo/card.webp
    <cache>/images/index.json      url -> file, size, sha256, type, fetched_at, last_used

The file extension comes from the bytes (PNG/JPEG/WEBP/GIF signature),
not from the URL - the API URLs have none. A body that is not an image
(an HTML error page, say) is rejected and never cached.

A hit costs no request. An entry is invalid (and downloaded again) if
its file is gone, its size differs from the index or it is older than
`max_age`. prune(max_bytes) removes least recently used files.
"""

from __future__ import annotations

import hashlib
import re
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .fs import atomic_write_bytes, read_json, write_json
from .http_client import IHttpClient, RemoteServiceError

SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
)


def sniff_image(data: bytes) -> tuple[str, str]:
    """(extension, content type) of an image, or RemoteServiceError."""
    for magic, ext, mime in SIGNATURES:
        if data.startswith(magic):
            return ext, mime
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    raise RemoteServiceError("response is not an image")


@dataclass(frozen=True)
class CachedImage:
    url: str
    path: Path
    size: int
    content_type: str
    from_cache: bool


@dataclass(frozen=True)
class CacheStats:
    files: int
    bytes: int
    hits: int
    misses: int
    root: Path

    @property
    def megabytes(self) -> float:
        return self.bytes / 1_048_576


class ImageCache:
    INDEX = "index.json"

    def __init__(self, http: IHttpClient, root: str | Path, *, max_age: float | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        self._http = http
        self._root = Path(root)
        self._max_age = max_age
        self._clock = clock
        self._index: dict[str, dict] | None = None
        self.hits = 0
        self.misses = 0

    @property
    def root(self) -> Path:
        return self._root

    # -- index -------------------------------------------------------------------------

    def _entries(self) -> dict[str, dict]:
        if self._index is None:
            try:
                raw, _ = read_json(self._root / self.INDEX)
                self._index = raw if isinstance(raw, dict) else {}
            except (FileNotFoundError, ValueError):
                self._index = {}
        return self._index

    def _flush(self) -> None:
        write_json(self._root / self.INDEX, self._entries())

    def relative_path(self, url: str, ext: str) -> Path:
        """characters/albedo/icon-big.<ext> - safe parts only, no '..'."""
        raw = urllib.parse.unquote(urllib.parse.urlparse(url).path)
        parts = [re.sub(r"[^A-Za-z0-9._-]", "_", p) for p in raw.split("/") if p not in ("", ".", "..")]
        if not parts:
            parts = [hashlib.sha256(url.encode()).hexdigest()[:16]]
        return Path(*parts[:-1], f"{parts[-1]}.{ext}")

    def _valid(self, entry: dict) -> Path | None:
        path = self._root / entry.get("file", "")
        if not entry.get("file") or not path.is_file() or path.stat().st_size != entry.get("size"):
            return None
        if self._max_age is not None and self._clock() - entry.get("fetched_at", 0) > self._max_age:
            return None
        return path

    # -- API ---------------------------------------------------------------------------

    def lookup(self, url: str) -> CachedImage | None:
        """The local copy if there is a valid one - never touches the network."""
        entry = self._entries().get(url)
        path = self._valid(entry) if entry else None
        if path is None:
            return None
        return CachedImage(url, path, entry["size"], entry.get("type", ""), True)

    def get(self, url: str) -> CachedImage:
        cached = self.lookup(url)
        if cached is not None:
            self.hits += 1
            self._entries()[url]["last_used"] = self._clock()
            self._flush()
            return cached
        data = self._http.get_bytes(url)
        ext, mime = sniff_image(data)
        relative = self.relative_path(url, ext)
        atomic_write_bytes(self._root / relative, data)
        self.misses += 1
        now = self._clock()
        self._entries()[url] = {"file": relative.as_posix(), "size": len(data), "type": mime,
                                "sha256": hashlib.sha256(data).hexdigest(), "fetched_at": now, "last_used": now}
        self._flush()
        return CachedImage(url, self._root / relative, len(data), mime, False)

    def stats(self) -> CacheStats:
        entries = [e for e in self._entries().values() if self._valid(e)]
        return CacheStats(len(entries), sum(e["size"] for e in entries), self.hits, self.misses, self._root)

    def prune(self, max_bytes: int) -> int:
        """Drops least recently used images until the cache fits in max_bytes."""
        entries = self._entries()
        order = sorted(entries.items(), key=lambda kv: kv[1].get("last_used", 0))
        total = sum(e.get("size", 0) for _, e in order)
        removed = 0
        for url, entry in order:
            if total <= max_bytes:
                break
            (self._root / entry.get("file", "")).unlink(missing_ok=True)
            total -= entry.get("size", 0)
            del entries[url]
            removed += 1
        self._flush()
        return removed

    def clear(self) -> int:
        entries = self._entries()
        count = len(entries)
        for entry in entries.values():
            if entry.get("file"):
                (self._root / entry["file"]).unlink(missing_ok=True)
        entries.clear()
        self._flush()
        return count
