import json
import re
from datetime import date

import pytest

from scrapers.ametller import (
    SITEMAP_URL,
    AmetllerScraper,
    _clean_ean,
    category_listing,
    top_level_category_urls,
)
from scrapers.base import ScraperError
from scrapers.units import Quantity
from tests.conftest import fixture_text

CATEGORY = fixture_text("ametller", "category_lacteos_p1.html")
SITEMAP = fixture_text("ametller", "sitemap_categories.xml")


def parse(html=CATEGORY):
    return {p.sku: p for p in AmetllerScraper(None, None, date(2026, 11, 29)).parse(html)}


def test_parse_category_products():
    milk = parse()["59549"]
    assert milk.name == "Leche fresca entera A2 Llet Llet 1,5L"
    assert milk.price_cents == 219
    assert milk.quantity == Quantity("l", 1.5)
    assert milk.ean == "8436607853718"
    assert milk.brand == "LLET LLET"
    assert milk.category == "Lácteos y huevos"
    assert milk.price_type == "habitual"
    assert milk.extra_prices == []


def test_kg_unit_measure():
    yogurt = parse()["12834"]
    assert yogurt.quantity == Quantity("kg", 0.5)


def test_club_price_is_a_separate_loyalty_price():
    cheese = parse()["58038"]
    assert cheese.price_cents == 240
    assert cheese.price_type == "habitual"
    assert cheese.extra_prices == [("fidelitzacio", 189, "PRECIO CLUB")]


def _with_products(products):
    state = {"__PRELOADED_STATE__": {"pageProps": {"categorySeo": {
        "found": True, "name": "Fruta", "productsTotal": len(products), "page": 1, "products": products}}}}
    return f'<script id="mobify-data" type="application/json">{json.dumps(state)}</script>'


def test_multibuy_promotion_kept_as_text():
    html = _with_products([{
        "productId": "301", "name": "Aguacate extra - unidad", "price": 2.25,
        "unitMeasure": "KG", "unitQuantity": 0.265, "ean": "8436583956007", "c_isSale": True,
        "productPromotions": [{"calloutMsg": '<p style="x">2x4€</p>', "promotionId": "1"}],
    }])
    avocado = parse(html)["301"]
    assert avocado.promotion == "2x4€"
    assert avocado.extra_prices == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("8436583956007", "8436583956007"), ("2300000012345", None), ("12AB", None), ("", None), (None, None)],
)
def test_clean_ean(raw, expected):
    assert _clean_ean(raw) == expected


def test_missing_state_raises():
    with pytest.raises(ScraperError):
        category_listing("<html></html>")


def test_top_level_spanish_categories_only():
    assert top_level_category_urls(SITEMAP) == [
        "https://www.ametllerorigen.com/es/fruta",
        "https://www.ametllerorigen.com/es/lacteos-y-huevos",
    ]


def _page(products_total: int, ids: list[str]) -> str:
    """The real fixture, with its product list replaced to simulate pagination."""
    m = re.search(r'(<script id="mobify-data"[^>]*>)(.*?)(</script>)', CATEGORY, re.S)
    state = json.loads(m.group(2))
    listing = state["__PRELOADED_STATE__"]["pageProps"]["categorySeo"]
    template = listing["products"][0]
    listing["products"] = [dict(template, productId=i, id=i) for i in ids]
    listing["productsTotal"] = products_total
    return CATEGORY.replace(m.group(2), json.dumps(state, ensure_ascii=False))


def test_collect_follows_pagination(tmp_path, make_fetcher):
    base = "https://www.ametllerorigen.com/es"
    routes = {
        SITEMAP_URL: (200, SITEMAP, "application/xml"),
        f"{base}/fruta": (200, _page(3, ["1", "2"]), "text/html"),
        f"{base}/fruta?page=2": (200, _page(3, ["3"]), "text/html"),
        f"{base}/lacteos-y-huevos": (200, _page(1, ["4"]), "text/html"),
    }
    fetcher, requested, _ = make_fetcher(routes)
    paths = list(AmetllerScraper(fetcher, tmp_path, date(2026, 11, 29)).collect())
    assert [p.name for p in paths] == [
        "index_sitemap_categories.xml.gz",
        "cat_fruta_p001.html.gz",
        "cat_fruta_p002.html.gz",
        "cat_lacteos-y-huevos_p001.html.gz",
    ]
    assert f"{base}/fruta?page=3" not in requested
