from datetime import date

from scrapers.aldi import SITEMAP_URL, AldiScraper, leaf_category_urls
from scrapers.base import read_capture
from scrapers.units import Quantity
from tests.conftest import fixture_text

CATEGORY = fixture_text("aldi", "category_leche.html")
SITEMAP = fixture_text("aldi", "sitemap_pages.xml")


def parse():
    return AldiScraper(None, None, date(2026, 11, 29)).parse(CATEGORY)


def test_parse_category_products():
    products = {p.sku: p for p in parse()}
    milk = products["970000"]
    assert milk.name == "Bebida de almendras MYVAY®"
    assert milk.price_cents == 105
    assert milk.quantity == Quantity("l", 1.0)
    assert milk.pack_size == "1 l unidad"
    assert milk.ean is None
    assert milk.category == "Lácteos y huevos > Leche y bebidas vegetales"
    assert milk.url == "https://www.aldi.es/producto/bebida-de-almendras-970000.html"
    assert milk.price_type == "habitual"


def test_pack_of_several_units():
    shake = {p.sku: p for p in parse()}["601202000"]
    assert shake.pack_size == "pack de 6 x 200 ml"
    assert shake.quantity == Quantity("l", 1.2)


def test_short_validity_is_an_offer():
    offer = {p.sku: p for p in parse()}["999901"]
    assert offer.price_type == "oferta"
    assert offer.promotion == "vàlid fins 2026-07-13"


def test_product_without_price_is_skipped():
    assert "999902" not in {p.sku for p in parse()}


def test_leaf_categories_skip_parents_and_brands():
    urls = leaf_category_urls(SITEMAP)
    assert urls == [
        "https://www.aldi.es/productos/lacteos-y-huevos/leche-y-bebidas-vegetales.html",
        "https://www.aldi.es/productos/lacteos-y-huevos/mantequilla-margarina-y-nata.html",
        "https://www.aldi.es/productos/lacteos-y-huevos/yogures-y-postres-lacteos.html",
    ]


def test_collect_saves_raw_captures_offline(tmp_path, make_fetcher):
    routes = {SITEMAP_URL: (200, SITEMAP, "application/xml")}
    for url in leaf_category_urls(SITEMAP):
        routes[url] = (200, CATEGORY, "text/html; charset=utf-8")
    # One category fails: the others must still be collected.
    routes["https://www.aldi.es/productos/lacteos-y-huevos/mantequilla-margarina-y-nata.html"] = (
        404, "missing", "text/html")
    fetcher, requested, _ = make_fetcher(routes)
    scraper = AldiScraper(fetcher, tmp_path, date(2026, 11, 29))

    paths = list(scraper.collect())

    names = [p.name for p in paths]
    assert names == [
        "index_sitemap_pages.xml.gz",
        "cat_lacteos-y-huevos__leche-y-bebidas-vegetales.html.gz",
        "cat_lacteos-y-huevos__yogures-y-postres-lacteos.html.gz",
    ]
    assert all(p.parent == tmp_path / "aldi" / "2026-11-29" for p in paths)
    assert read_capture(paths[1]) == CATEGORY
    assert len(scraper.page_errors) == 1
    assert requested[0] == "https://www.aldi.es/robots.txt"
