from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from db.store import connect
from scrapers.base import Fetcher

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_text(*parts: str) -> str:
    return FIXTURES.joinpath(*parts).read_text(encoding="utf-8")


@pytest.fixture
def db(tmp_path):
    conn = connect(tmp_path / "test.db")
    yield conn
    conn.close()


@pytest.fixture
def make_fetcher() -> Callable[..., tuple[Fetcher, list[str], list[float]]]:
    """Build an offline Fetcher. ``routes`` maps URL -> (status, body, content_type)."""

    def build(routes: dict[str, tuple[int, str, str]], default_robots: str = "User-agent: *\nDisallow:\n"):
        requested: list[str] = []
        sleeps: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            requested.append(url)
            assert request.headers["User-Agent"].startswith("comparador-personal/")
            if url in routes:
                status, body, ctype = routes[url]
                return httpx.Response(status, text=body, headers={"content-type": ctype})
            if url.endswith("/robots.txt"):
                return httpx.Response(200, text=default_robots, headers={"content-type": "text/plain"})
            return httpx.Response(404, text="not found", headers={"content-type": "text/plain"})

        fetcher = Fetcher(transport=httpx.MockTransport(handler), sleep=sleeps.append)
        return fetcher, requested, sleeps

    return build
