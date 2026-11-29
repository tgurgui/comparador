from datetime import date

from run_daily import run_one
from scrapers.aldi import SITEMAP_URL, AldiScraper, leaf_category_urls
from scrapers.bonpreu import BonpreuScraper
from tests.conftest import fixture_text

DAY = date(2026, 11, 29)
SITEMAP = fixture_text("aldi", "sitemap_pages.xml")
CATEGORY = fixture_text("aldi", "category_leche.html")


def aldi_routes(category_status=200):
    routes = {SITEMAP_URL: (200, SITEMAP, "application/xml")}
    for url in leaf_category_urls(SITEMAP):
        routes[url] = (category_status, CATEGORY, "text/html")
    return routes


def last_run(db):
    return db.execute("SELECT * FROM execucions ORDER BY id DESC LIMIT 1").fetchone()


def test_full_run_stores_prices_and_captures(db, tmp_path, make_fetcher):
    fetcher, _, _ = make_fetcher(aldi_routes())
    assert run_one(db, AldiScraper, fetcher, tmp_path, DAY) == "ok"
    run = last_run(db)
    assert (run["estat"], run["n_captures"]) == ("ok", 4)
    assert db.execute("SELECT COUNT(DISTINCT producte_id) FROM preus").fetchone()[0] == 6
    states = dict(db.execute("SELECT estat_parser, COUNT(*) FROM captures GROUP BY estat_parser").fetchall())
    assert states == {"index": 1, "ok": 3}


def test_reparse_works_without_network(db, tmp_path, make_fetcher):
    fetcher, _, _ = make_fetcher(aldi_routes())
    run_one(db, AldiScraper, fetcher, tmp_path, DAY)
    db.execute("DELETE FROM preus")
    assert run_one(db, AldiScraper, None, tmp_path, DAY, reparse=True) == "ok"
    assert db.execute("SELECT COUNT(*) FROM preus").fetchone()[0] == 6


def test_blocked_site_stops_and_is_recorded(db, tmp_path, make_fetcher):
    fetcher, requested, _ = make_fetcher(aldi_routes(category_status=403))
    assert run_one(db, AldiScraper, fetcher, tmp_path, DAY) == "bloquejat"
    # Stopped at the first blocked page: no further categories were requested.
    assert sum("/productos/" in u for u in requested) == 1
    assert "HTTP 403" in last_run(db)["error"]


def test_disabled_scraper_is_recorded_not_run(db, tmp_path):
    assert run_one(db, BonpreuScraper, None, tmp_path, DAY) == "desactivat"
    assert "robots.txt" in last_run(db)["error"]


def test_parser_error_does_not_stop_the_chain(db, tmp_path, make_fetcher):
    routes = aldi_routes()
    first = leaf_category_urls(SITEMAP)[0]
    routes[first] = (200, "<html>sense dades</html>", "text/html")
    fetcher, _, _ = make_fetcher(routes)
    assert run_one(db, AldiScraper, fetcher, tmp_path, DAY) == "parcial"
    assert db.execute("SELECT COUNT(*) FROM captures WHERE estat_parser = 'error'").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM captures WHERE estat_parser = 'ok'").fetchone()[0] == 2
