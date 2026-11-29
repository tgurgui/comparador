import gzip
from datetime import date

import pytest

from scrapers.base import (
    BlockedError,
    FetchError,
    RobotsDisallowedError,
    Scraper,
    read_capture,
)

URL = "https://example.test/page"


def test_honest_user_agent_and_robots_checked_first(make_fetcher):
    fetcher, requested, _ = make_fetcher({URL: (200, "<html>ok</html>", "text/html")})
    assert fetcher.get(URL).text == "<html>ok</html>"
    assert requested == ["https://example.test/robots.txt", URL]


def test_robots_disallow_stops_request(make_fetcher):
    fetcher, requested, _ = make_fetcher({}, default_robots="User-agent: *\nDisallow: /page\n")
    with pytest.raises(RobotsDisallowedError):
        fetcher.get(URL)
    assert URL not in requested


def test_missing_robots_allows_everything(make_fetcher):
    fetcher, _, _ = make_fetcher(
        {
            "https://example.test/robots.txt": (404, "nope", "text/html"),
            URL: (200, "ok", "text/plain"),
        }
    )
    assert fetcher.get(URL).text == "ok"


def test_minimum_delay_between_requests_same_domain(make_fetcher):
    fetcher, _, sleeps = make_fetcher({URL: (200, "ok", "text/plain")})
    fetcher.get(URL)
    fetcher.get(URL)
    assert sleeps, "the second request to the same domain must wait"
    assert all(0 < s <= 2.0 for s in sleeps)


@pytest.mark.parametrize("status", [401, 403, 429])
def test_blocking_status_is_not_retried(make_fetcher, status):
    fetcher, requested, _ = make_fetcher({URL: (status, "blocked", "text/html")})
    with pytest.raises(BlockedError):
        fetcher.get(URL)
    assert requested.count(URL) == 1


def test_server_errors_retry_three_times_with_backoff(make_fetcher):
    fetcher, requested, sleeps = make_fetcher({URL: (503, "down", "text/plain")})
    with pytest.raises(FetchError):
        fetcher.get(URL)
    assert requested.count(URL) == 4  # 1 attempt + 3 retries
    backoffs = [s for s in sleeps if s >= 2.0]
    assert backoffs[-3:] == [2.0, 4.0, 8.0]


def test_not_found_is_not_retried(make_fetcher):
    fetcher, requested, _ = make_fetcher({URL: (404, "missing", "text/html")})
    with pytest.raises(FetchError):
        fetcher.get(URL)
    assert requested.count(URL) == 1


def test_antibot_page_raises_blocked(make_fetcher):
    body = '<html><script src="/_Incapsula_Resource?x=1"></script></html>'
    fetcher, _, _ = make_fetcher({URL: (200, body, "text/html")})
    with pytest.raises(BlockedError):
        fetcher.get(URL)


def test_large_page_mentioning_captcha_is_not_a_block(make_fetcher):
    body = "<html>" + "x" * 20000 + "recaptcha-widget</html>"
    fetcher, _, _ = make_fetcher({URL: (200, body, "text/html")})
    assert fetcher.get(URL).status_code == 200


class _Dummy(Scraper):
    code = "dummy"
    name = "Dummy"

    def collect(self):
        yield from ()

    def parse(self, content):
        return []


def test_save_capture_is_gzipped_and_dated(tmp_path):
    scraper = _Dummy(None, tmp_path, date(2026, 11, 29))
    path = scraper.save_capture("cat_llet/sencera?", b"<html>hola</html>")
    assert path.parent == tmp_path / "dummy" / "2026-11-29"
    assert path.name == "cat_llet_sencera.html.gz"
    assert gzip.decompress(path.read_bytes()) == b"<html>hola</html>"
    assert read_capture(path) == "<html>hola</html>"
