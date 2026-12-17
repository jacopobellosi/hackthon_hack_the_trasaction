"""On-disk cache of completed scans, one JSON file per scanned URL.

Two jobs, both about keeping a live demo alive on free API tiers:

* replay: a scan of the same URL within ``SCAN_CACHE_TTL_S`` is streamed back from
  disk instead of spending LLM and search quota again;
* fallback: when a check errors (quota exhausted, provider down, timeout) and an
  earlier scan of the same URL has a real result for it, that result is reused and
  marked with the date it was observed.

Scans with an IBAN are never cached: the payee check is about that IBAN, and the
IBAN must not be written to disk.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class CachedScan:
    summary: dict[str, Any]
    saved_at: float  # unix time

    @property
    def age_s(self) -> float:
        return time.time() - self.saved_at

    def result(self, check_id: str) -> dict[str, Any] | None:
        for r in self.summary.get("results", []):
            if r.get("id") == check_id:
                return r
        return None


class ScanCache:
    def __init__(self, directory: str | Path, ttl_s: float):
        self.dir = Path(directory)
        self.ttl_s = ttl_s

    def _path(self, url: str) -> Path:
        return self.dir / f"{hashlib.sha256(url.encode()).hexdigest()[:24]}.json"

    def load(self, url: str) -> CachedScan | None:
        path = self._path(url)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return CachedScan(summary=raw["summary"], saved_at=float(raw["saved_at"]))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("unreadable scan cache file %s, ignored", path)
            return None

    def fresh(self, cached: CachedScan | None) -> bool:
        return cached is not None and self.ttl_s > 0 and cached.age_s < self.ttl_s

    def save(self, url: str, summary: dict[str, Any]) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self._path(url).with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"saved_at": time.time(), "summary": summary}, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self._path(url))
        except OSError:
            log.exception("cannot write scan cache for %s", url)


def from_settings(settings: Any) -> ScanCache | None:
    directory = getattr(settings, "scan_cache_dir", None)
    if not directory:
        return None
    return ScanCache(directory, getattr(settings, "scan_cache_ttl_s", 0.0) or 0.0)


_default: list[ScanCache | None] = []


def default_cache() -> ScanCache | None:
    """The app-wide cache from settings (built once). Tests replace this function."""
    if not _default:
        from app.config import get_settings

        _default.append(from_settings(get_settings()))
    return _default[0]
