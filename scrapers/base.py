"""Shared scraper infrastructure: polite HTTP fetching, robots.txt, raw captures.

Rules enforced here (see CLAUDE.md):
- honest User-Agent, never a spoofed browser;
- robots.txt is checked before every request;
- at least 2 seconds between requests to the same domain;
- at most 3 retries with exponential backoff, only for transient errors;
- 401/403/429 or an anti-bot page stops the scraper immediately (no retries);
- every response is saved raw (gzipped) before it is parsed.
"""

from __future__ import annotations

import gzip
import logging
import re
import time
import urllib.robotparser
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from scrapers.units import Quantity

USER_AGENT = "comparador-personal/0.1 (us personal)"
MIN_DELAY_SECONDS = 2.0
MAX_RETRIES = 3
BACKOFF_SECONDS = 2.0
TIMEOUT_SECONDS = 30.0

log = logging.getLogger(__name__)

# Markers of anti-bot systems. If we see one we stop; we never try to solve it.
_HARD_BLOCK_MARKERS = re.compile(r"_Incapsula_Resource|cf-chl-|aws-waf-token|challenge-platform")
# Generic words that only mean a block on a small page (real pages may mention them in JS).
_SOFT_BLOCK_MARKERS = re.compile(r"captcha|Request blocked|Access Denied", re.IGNORECASE)
_SOFT_BLOCK_MAX_BYTES = 15000


class ScraperError(Exception):
    """Base class for scraper failures."""


class BlockedError(ScraperError):
    """The site refused access (403/429, anti-bot page). Never retried."""


class RobotsDisallowedError(ScraperError):
    """robots.txt does not allow this URL for our User-Agent."""


class FetchError(ScraperError):
    """Non-transient HTTP error, or retries exhausted."""


class NoInputError(ScraperError):
    """A manual import found nothing to import (not an error: the user saved nothing)."""


@dataclass
class ScrapedProduct:
    sku: str
    name: str
    price_cents: int
    quantity: Quantity | None
    pack_size: str | None = None
    ean: str | None = None
    brand: str | None = None
    category: str | None = None
    url: str | None = None
    price_type: str = "habitual"  # habitual | oferta | fidelitzacio
    promotion: str | None = None
    # Additional prices the same day, e.g. a loyalty-card price: (price_type, cents, text).
    extra_prices: list[tuple[str, int, str | None]] = field(default_factory=list)


class Fetcher:
    """Polite HTTP client shared by all scrapers of one run."""

    def __init__(
        self,
        user_agent: str = USER_AGENT,
        min_delay: float = MIN_DELAY_SECONDS,
        max_retries: int = MAX_RETRIES,
        backoff: float = BACKOFF_SECONDS,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.user_agent = user_agent
        self.min_delay = min_delay
        self.max_retries = max_retries
        self.backoff = backoff
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        # Cookies live only in memory for the lifetime of this client; nothing is persisted.
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Language": "ca,es;q=0.8"},
            timeout=TIMEOUT_SECONDS,
            follow_redirects=True,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Fetcher:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _throttle(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            wait = self.min_delay - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request[host] = self._clock()

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            resp = self._request(robots_url)
            if resp.status_code == 200:
                rp.parse(resp.text.splitlines())
            elif resp.status_code in (401, 403):
                rp.disallow_all = True
            else:  # 404 or similar: no robots.txt means no restrictions
                rp.allow_all = True
            self._robots[origin] = rp
        return self._robots[origin]

    def _request(self, url: str) -> httpx.Response:
        host = urlsplit(url).netloc
        attempt = 0
        while True:
            self._throttle(host)
            try:
                resp = self._client.get(url)
            except httpx.TransportError as exc:
                error: str = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code in (401, 403, 429):
                    raise BlockedError(f"HTTP {resp.status_code} a {url}")
                if resp.status_code < 500:
                    return resp
                error = f"HTTP {resp.status_code}"
            attempt += 1
            if attempt > self.max_retries:
                raise FetchError(f"{error} a {url} després de {self.max_retries} reintents")
            wait = self.backoff * 2 ** (attempt - 1)
            log.warning("%s a %s; reintent %d en %.0f s", error, url, attempt, wait)
            self._sleep(wait)

    def get(self, url: str) -> httpx.Response:
        if not self._robots_for(url).can_fetch(self.user_agent, url):
            raise RobotsDisallowedError(f"robots.txt no permet {url}")
        resp = self._request(url)
        if resp.status_code >= 400:
            raise FetchError(f"HTTP {resp.status_code} a {url}")
        if "html" in resp.headers.get("content-type", ""):
            text = resp.text
            if _HARD_BLOCK_MARKERS.search(text) or (
                len(resp.content) < _SOFT_BLOCK_MAX_BYTES and _SOFT_BLOCK_MARKERS.search(text)
            ):
                raise BlockedError(f"Protecció antibot detectada a {url}")
        return resp


class Scraper(ABC):
    """One subclass per supermarket. Never mix logic between chains."""

    code: str
    name: str
    enabled: bool = True
    disabled_reason: str | None = None
    postal_code_ref: str | None = None
    store_ref: str | None = None

    def __init__(self, fetcher: Fetcher | None, capture_root: Path, run_date: date) -> None:
        self.fetcher = fetcher
        self.capture_root = capture_root
        self.run_date = run_date
        # Non-fatal errors on individual pages (the run continues; status becomes "parcial").
        self.page_errors: list[str] = []

    @property
    def capture_dir(self) -> Path:
        return self.capture_root / self.code / self.run_date.isoformat()

    def save_capture(self, name: str, content: bytes, ext: str = "html", day: date | None = None) -> Path:
        """Store the raw response gzipped: captures/<code>/<YYYY-MM-DD>/<name>.<ext>.gz

        ``day`` defaults to the run date; manual imports pass the day the page was loaded.
        """
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
        folder = self.capture_root / self.code / day.isoformat() if day else self.capture_dir
        path = folder / f"{safe}.{ext}.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wb") as fh:
            fh.write(content)
        return path

    def fetch(self, url: str) -> httpx.Response:
        if self.fetcher is None:
            raise ScraperError("Aquest scraper no té client HTTP (mode re-parseig)")
        return self.fetcher.get(url)

    def fetch_page(self, url: str) -> httpx.Response | None:
        """Fetch one listing page; a plain HTTP error skips the page instead of the chain.

        BlockedError and RobotsDisallowedError still propagate and stop the scraper.
        """
        try:
            return self.fetch(url)
        except FetchError as exc:
            log.warning("%s: %s", self.code, exc)
            self.page_errors.append(str(exc))
            return None

    @abstractmethod
    def collect(self) -> Iterator[Path]:
        """Download every page needed for today's prices, saving each one raw.

        Yields the path of every saved capture as soon as it is written.
        """

    @staticmethod
    def is_index_capture(path: Path) -> bool:
        """Captures that list pages (sitemaps) rather than products."""
        return path.name.startswith("index_")

    @abstractmethod
    def parse(self, content: str) -> list[ScrapedProduct]:
        """Extract products from one raw product-listing capture. Must work offline."""


def read_capture(path: Path) -> str:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return fh.read()


class DisabledScraper(Scraper):
    """Placeholder for chains that cannot be scraped under the project rules."""

    enabled = False

    def collect(self) -> Iterator[Path]:
        raise ScraperError(self.disabled_reason or "Scraper desactivat")

    def parse(self, content: str) -> list[ScrapedProduct]:
        return []
