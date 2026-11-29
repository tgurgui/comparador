"""Aldi (aldi.es).

Product data is server-rendered inside ``<script id="__NEXT_DATA__">`` on each
leaf category page (``props.pageProps.algoliaState.initialResults``), with up to
1000 products per page. robots.txt allows these pages; the site has no EAN.
Prices are the "península" region ones (Baleares/Canarias may differ).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from scrapers.base import ScrapedProduct, Scraper, ScraperError
from scrapers.units import parse_pack_size, to_cents

log = logging.getLogger(__name__)

BASE_URL = "https://www.aldi.es"
SITEMAP_URL = f"{BASE_URL}/sitemaps/.aldi-nord-sitemap-pages.xml"
# Brand pages repeat products already listed in their real category.
SKIPPED_SECTIONS = {"marcas"}
# A price valid for less than this is treated as a temporary offer.
OFFER_MAX_DAYS = 60

_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_LOC_RE = re.compile(r"<loc>\s*(https://www\.aldi\.es/productos/[^<\s]+\.html)\s*</loc>")


def leaf_category_urls(sitemap_xml: str) -> list[str]:
    """Category pages that have no sub-categories (only those list products)."""
    urls = sorted(set(_LOC_RE.findall(sitemap_xml)))
    stems = [u.removesuffix(".html") for u in urls]
    leaves = []
    for url in urls:
        stem = url.removesuffix(".html")
        if any(s.startswith(stem + "/") for s in stems):
            continue
        section = stem.split("/productos/", 1)[1].split("/", 1)[0]
        if section in SKIPPED_SECTIONS:
            continue
        leaves.append(url)
    return leaves


def _algolia_results(html: str) -> list[dict]:
    m = _NEXT_DATA_RE.search(html)
    if not m:
        raise ScraperError("No s'ha trobat __NEXT_DATA__ a la pàgina d'Aldi")
    data = json.loads(m.group(1))
    state = data.get("props", {}).get("pageProps", {}).get("algoliaState") or {}
    results = []
    for index in (state.get("initialResults") or {}).values():
        results.extend(index.get("results") or [])
    return results


def _price_type(current: dict) -> str:
    start, end = current.get("validFrom"), current.get("validUntil")
    if isinstance(start, (int, float)) and isinstance(end, (int, float)):
        if (end - start) / 86400 < OFFER_MAX_DAYS:
            return "oferta"
    return "habitual"


def _category(hit: dict) -> str | None:
    levels = hit.get("hierarchicalCategories") or {}
    for key in sorted(levels, reverse=True):
        values = levels[key]
        if values:
            return values[0]
    return hit.get("mainCategoryID")


def parse_hits(hits: list[dict]) -> list[ScrapedProduct]:
    products = []
    for hit in hits:
        current = hit.get("currentPrice") or {}
        price = current.get("priceValue")
        sku = hit.get("objectID")
        if price is None or not sku:
            continue  # products without a published price (e.g. some fresh produce)
        sales_unit = hit.get("salesUnit")
        brand = hit.get("brandName")
        name = hit.get("name") or ""
        price_type = _price_type(current)
        valid_until = current.get("validUntil")
        promotion = None
        if price_type == "oferta" and isinstance(valid_until, (int, float)):
            until = datetime.fromtimestamp(valid_until, tz=timezone.utc).date().isoformat()
            promotion = f"vàlid fins {until}"
        products.append(
            ScrapedProduct(
                sku=str(sku),
                name=f"{name} {brand}".strip() if brand else name,
                price_cents=to_cents(price),
                quantity=parse_pack_size(sales_unit),
                pack_size=sales_unit,
                ean=None,
                brand=brand,
                category=_category(hit),
                url=f"{BASE_URL}/producto/{hit['productSlug']}.html" if hit.get("productSlug") else None,
                price_type=price_type,
                promotion=promotion,
            )
        )
    return products


class AldiScraper(Scraper):
    code = "aldi"
    name = "Aldi"
    postal_code_ref = "08800"
    store_ref = "regió península (pen)"

    def collect(self) -> Iterator[Path]:
        sitemap = self.fetch(SITEMAP_URL)
        yield self.save_capture("index_sitemap_pages", sitemap.content, ext="xml")
        urls = leaf_category_urls(sitemap.text)
        if not urls:
            raise ScraperError("El sitemap d'Aldi no conté cap categoria de productes")
        log.info("Aldi: %d categories", len(urls))
        for url in urls:
            resp = self.fetch_page(url)
            if resp is None:
                continue
            slug = url.split("/productos/", 1)[1].removesuffix(".html").replace("/", "__")
            yield self.save_capture(f"cat_{slug}", resp.content)
            try:
                results = _algolia_results(resp.text)
            except (ScraperError, ValueError):
                continue  # recorded as a parser error when the capture is parsed
            for result in results:
                if (result.get("nbPages") or 1) > 1:
                    msg = f"{url} té {result['nbPages']} pàgines; només es llegeix la primera"
                    log.warning("Aldi: %s", msg)
                    self.page_errors.append(msg)

    def parse(self, content: str) -> list[ScrapedProduct]:
        products = []
        for result in _algolia_results(content):
            products.extend(parse_hits(result.get("hits") or []))
        return products
