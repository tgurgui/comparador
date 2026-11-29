"""Manual imports: data the user saved from their own browser, never fetched by us.

For chains whose sites cannot be scraped under the project rules (see CLAUDE.md),
the user browses the shop normally and exports a HAR file from the browser's
developer tools (Network → Export HAR) into ``entrades/<code>/``.

The importer makes no network requests. From each HAR it keeps only the response
bodies of an allow-list of URLs (product data), saved as ordinary gzipped
captures — unchanged, except for per-user fields a chain's ``sanitize`` removes.
Everything else in the HAR — request/response headers, cookies, tokens, other
URLs — is discarded, and the HAR file is deleted once its captures are written,
so no session data stays on disk.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from abc import abstractmethod
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

from scrapers.base import NoInputError, Scraper

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
# COMPARADOR_ENTRADES lets Docker keep the inbox on a host volume.
DEFAULT_INBOX = Path(os.environ.get("COMPARADOR_ENTRADES") or ROOT / "entrades")


class HarError(Exception):
    """The file is not a readable HAR."""


def har_entries(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data["log"]["entries"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HarError(f"{path.name} no és un fitxer HAR vàlid: {exc}") from exc


def response_body(entry: dict) -> bytes | None:
    content = (entry.get("response") or {}).get("content") or {}
    text = content.get("text")
    if text is None:
        return None
    if content.get("encoding") == "base64":
        return base64.b64decode(text)
    return text.encode("utf-8")


def entry_time(entry: dict) -> datetime:
    """When the browser made the request, in local time."""
    raw = entry.get("startedDateTime") or ""
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return datetime.now().astimezone()


class ManualImporter(Scraper):
    """A source fed by files the user saved; ``collect`` reads the inbox instead of the web."""

    def __init__(self, fetcher, capture_root: Path, run_date: date, inbox_root: Path | None = None) -> None:
        super().__init__(None, capture_root, run_date)  # never uses the network
        self.inbox_root = inbox_root or DEFAULT_INBOX

    @property
    def inbox(self) -> Path:
        return self.inbox_root / self.code

    @abstractmethod
    def capture_name(self, entry: dict) -> str | None:
        """Capture name for an allow-listed HAR entry, or None to discard the response.

        ``entry["request"]`` has the ``url``, the ``method`` and, for PUT/POST, ``postData``.
        """

    def sanitize(self, body: bytes) -> bytes:
        """Remove per-user fields (basket, purchase history…) before saving. Default: none."""
        return body

    def collect(self) -> Iterator[Path]:
        hars = sorted(self.inbox.glob("*.har")) if self.inbox.is_dir() else []
        if not hars:
            raise NoInputError(f"No hi ha cap fitxer .har a {self.inbox}")
        for har in hars:
            try:
                entries = har_entries(har)
            except HarError as exc:
                log.error("%s: %s", self.code, exc)
                self.page_errors.append(str(exc))
                continue  # left in place so the user can see it failed
            # Same URL seen several times: keep the latest response.
            selected: dict[tuple[date, str], tuple[datetime, bytes]] = {}
            for entry in entries:
                name = self.capture_name(entry)
                if name is None or (entry.get("response") or {}).get("status") != 200:
                    continue
                body = response_body(entry)
                if not body:
                    continue
                body = self.sanitize(body)
                when = entry_time(entry)
                key = (when.date(), name)
                if key not in selected or when >= selected[key][0]:
                    selected[key] = (when, body)
            log.info("%s: %s → %d respostes útils de %d", self.code, har.name, len(selected), len(entries))
            paths = []
            for (day, name), (when, body) in sorted(selected.items()):
                path = self.save_capture(name, body, ext="json", day=day)
                ts = when.timestamp()
                os.utime(path, (ts, ts))  # capture time = when the user loaded the page
                paths.append(path)
            if not selected:
                self.page_errors.append(f"{har.name}: cap resposta de producte reconeguda")
            har.unlink()  # contains headers and cookies: never kept
            yield from paths
